"""
Tahap 3 — Ekstraksi Paralel Dual-LLM (qwen4-35b & gemma4-31b via DeepTalk API).

Mengikuti persis system_prompt, skema JSON output, dan parameter (timeout=300,
temperature=0.1, max_tokens=4096) dari contoh_ekstraksi_kg_dosen.py, ditambah:
  - Rate limiter ketat: RPM <= 25, TPM <= 26.000, concurrency <= 2
  - Auto-save checkpoint per chunk ke JSONL (aman untuk resume kapan saja)
  - Flag --surah 1 untuk uji coba sampel kecil (QS. Al-Fatihah) sebelum skala penuh

Contoh pemakaian:
  python 03_extract_dual_llm.py --surah 1
  python 03_extract_dual_llm.py --surah 1 --models qwen4-35b,gemma4-31b
  python 03_extract_dual_llm.py --surah 1 --force
"""

import argparse
import json
import os
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI
from tqdm import tqdm

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

CHUNKS_IN = os.path.join(BASE_DIR, "output", "02_tafsir_chunks.jsonl")
RAW_JSONL = os.path.join(BASE_DIR, "Dataset_KG_Quran_6236.jsonl")
OUT_DIR = os.path.join(BASE_DIR, "output")

# Persis mengikuti contoh_ekstraksi_kg_dosen.py
SYSTEM_PROMPT = """
You are an expert in Quranic studies, information
extraction, and knowledge graph construction.

Extract semantic relationships exclusively from
the provided Quranic Tafsir passage.

Requirements:
1. Identify meaningful entities.
2. Identify relationships between entities.
3. Generate subject-predicate-object triples.
4. Provide exact textual evidence for each triple.
5. Preserve the Quranic verse and Tafsir references.
6. Do not introduce unsupported information.
7. Do not use external knowledge.
8. Return valid JSON only, without Markdown.

Output schema:
{
    "surah": "",
    "ayah": "",
    "tafsir_source": "",
    "triples": [
        {
            "subject": "",
            "subject_type": "",
            "predicate": "",
            "object": "",
            "object_type": "",
            "evidence": ""
        }
    ]
}
"""


class RateLimiter:
    """Thread-safe sliding-window rate limiter (RPM <= 25, TPM <= 26.000)."""

    def __init__(self, max_rpm: int = 25, max_tpm: int = 26000):
        self.max_rpm = max_rpm
        self.max_tpm = max_tpm
        self.req_times: deque[float] = deque()
        self.token_events: deque[tuple[float, int]] = deque()
        self.lock = threading.Lock()

    def _prune(self, now: float) -> None:
        cutoff = now - 60.0
        while self.req_times and self.req_times[0] < cutoff:
            self.req_times.popleft()
        while self.token_events and self.token_events[0][0] < cutoff:
            self.token_events.popleft()

    def wait_for_slot(self, estimated_tokens: int) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self._prune(now)
                used_tokens = sum(t for _, t in self.token_events)
                rpm_ok = len(self.req_times) < self.max_rpm
                tpm_ok = (used_tokens + estimated_tokens) <= self.max_tpm or len(self.token_events) == 0
                if rpm_ok and tpm_ok:
                    self.req_times.append(now)
                    self.token_events.append((now, estimated_tokens))
                    return
                wait_req = (self.req_times[0] + 60.5 - now) if not rpm_ok else 0.0
                wait_tok = (self.token_events[0][0] + 60.5 - now) if not tpm_ok else 0.0
                sleep_s = max(wait_req, wait_tok, 1.0)
            time.sleep(min(sleep_s, 10.0))

    def record_actual_tokens(self, estimated_tokens: int, actual_tokens: int) -> None:
        diff = actual_tokens - estimated_tokens
        if diff > 0:
            with self.lock:
                self.token_events.append((time.monotonic(), diff))


def clean_json_text(raw: str) -> str:
    txt = (raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    # Jika ada teks pengantar sebelum '{', ambil blok JSON utama
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end != -1 and end > start:
        return txt[start : end + 1]
    return txt


def load_done_ids(path: str) -> set[str]:
    done: set[str] = set()
    if not os.path.exists(path):
        return done
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if rec.get("parse_ok") and rec.get("chunk_id"):
                    done.add(rec["chunk_id"])
            except Exception:
                pass
    return done


def extract_one(
    client: OpenAI,
    limiter: RateLimiter,
    chunk: dict,
    model: str,
    max_retries: int = 2,
) -> dict:
    tafsir_data = {
        "surah": chunk["surah_name"],
        "ayah": chunk["ayah_label"],
        "tafsir_source": chunk["tafsir_source"],
        "tafsir_text": chunk["tafsir_text"],
    }
    user_content = json.dumps(tafsir_data, ensure_ascii=False)
    est_tokens = max(600, int(len(user_content) / 3.2) + 900)

    last_err = ""
    for attempt in range(1, max_retries + 1):
        limiter.wait_for_slot(est_tokens)
        t0 = time.perf_counter()
        try:
            model_max_tokens = 2048 if "gemma" in model.lower() else 4096
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.1,
                max_tokens=model_max_tokens,
            )
            elapsed = round(time.perf_counter() - t0, 3)
            raw_output = response.choices[0].message.content or ""
            usage = response.usage
            in_tok = usage.prompt_tokens if usage else 0
            out_tok = usage.completion_tokens if usage else 0
            tot_tok = usage.total_tokens if usage else 0
            limiter.record_actual_tokens(est_tokens, tot_tok)

            parsed = None
            parse_ok = False
            parse_err = ""
            try:
                parsed = json.loads(clean_json_text(raw_output))
                if isinstance(parsed, dict) and isinstance(parsed.get("triples"), list):
                    parse_ok = True
                else:
                    parse_err = "JSON valid tetapi field 'triples' bukan list."
            except Exception as pe:
                parse_err = str(pe)

            return {
                "chunk_id": chunk["chunk_id"],
                "unit_id": chunk["unit_id"],
                "surah_number": chunk["surah_number"],
                "surah_name": chunk["surah_name"],
                "ayah_label": chunk["ayah_label"],
                "ayah_numbers": chunk["ayah_numbers"],
                "chunk_index": chunk["chunk_index"],
                "total_chunks": chunk["total_chunks"],
                "model": model,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "parse_ok": parse_ok,
                "parse_error": parse_err,
                "triples_count": len(parsed["triples"]) if parse_ok and parsed else 0,
                "parsed": parsed,
                "raw_output": "" if parse_ok else raw_output,
                "latency_seconds": elapsed,
                "usage": {
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "total_tokens": tot_tok,
                },
            }
        except Exception as exc:
            last_err = str(exc)
            if attempt < max_retries:
                time.sleep(5 * attempt)

    return {
        "chunk_id": chunk["chunk_id"],
        "unit_id": chunk["unit_id"],
        "surah_number": chunk["surah_number"],
        "surah_name": chunk["surah_name"],
        "ayah_label": chunk["ayah_label"],
        "ayah_numbers": chunk["ayah_numbers"],
        "chunk_index": chunk["chunk_index"],
        "total_chunks": chunk["total_chunks"],
        "model": model,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "parse_ok": False,
        "parse_error": f"API error setelah {max_retries} percobaan: {last_err}",
        "triples_count": 0,
        "parsed": None,
        "raw_output": "",
        "latency_seconds": 0.0,
        "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Tahap 3: Ekstraksi Dual-LLM DeepTalk API")
    parser.add_argument("--surah", type=str, default="", help="Filter nomor surah, mis. '1' atau '67,68,69'")
    parser.add_argument("--juz", type=str, default="", help="Filter nomor juz (1-30), mis. '29' atau '28,29'")
    parser.add_argument("--out-dir", type=str, default="", help="Folder output khusus (default: output/), mis. 'Dataset_Juz29'")
    parser.add_argument("--limit", type=int, default=0, help="Batasi jumlah chunk (0 = semua)")
    parser.add_argument("--models", type=str, default="qwen4-35b,gemma4-31b", help="Daftar model dipisah koma")
    parser.add_argument("--concurrency", type=int, default=2, help="Maks concurrency (disarankan <= 2)")
    parser.add_argument("--force", action="store_true", help="Ekstrak ulang meskipun sudah ada di checkpoint")
    args = parser.parse_args()

    api_key = os.getenv("DEEPTALK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DEEPTALK_API_KEY belum diisi di file .env!")
    base_url = os.getenv("DEEPTALK_BASE_URL", "https://llms.deeptalk.id/v1").strip()

    if not os.path.exists(CHUNKS_IN):
        raise FileNotFoundError(f"Jalankan 02_preprocess_chunks.py dulu! Tidak ditemukan: {CHUNKS_IN}")

    chunks = []
    with open(CHUNKS_IN, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))

    if args.juz.strip():
        target_juz = {int(j.strip()) for j in args.juz.split(",") if j.strip()}
        ref_juz: dict[tuple[int, int], int] = {}
        if os.path.exists(RAW_JSONL):
            with open(RAW_JSONL, "r", encoding="utf-8") as fj:
                for line in fj:
                    line = line.strip()
                    if not line:
                        continue
                    row = json.loads(line)
                    ref_juz[(int(row["surah_number"]), int(row["ayah_number"]))] = int(row.get("juz", 0))
        chunks = [
            c for c in chunks
            if ref_juz.get((int(c["surah_number"]), int(c["ayah_start"])), 0) in target_juz
        ]

    if args.surah.strip():
        target_surahs = {int(s.strip()) for s in args.surah.split(",") if s.strip()}
        chunks = [c for c in chunks if int(c["surah_number"]) in target_surahs]

    if args.limit > 0:
        chunks = chunks[: args.limit]

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    max_workers = max(1, min(args.concurrency, 2))
    client = OpenAI(base_url=base_url, api_key=api_key, timeout=300, max_retries=1)
    limiter = RateLimiter(max_rpm=25, max_tpm=26000)

    out_dir = (
        args.out_dir.strip()
        if args.out_dir.strip() and os.path.isabs(args.out_dir.strip())
        else os.path.join(BASE_DIR, args.out_dir.strip())
        if args.out_dir.strip()
        else OUT_DIR
    )
    os.makedirs(out_dir, exist_ok=True)
    write_locks = {m: threading.Lock() for m in models}
    out_files = {m: os.path.join(out_dir, f"03_extracted_{m}.jsonl") for m in models}
    done_map = {m: (set() if args.force else load_done_ids(out_files[m])) for m in models}

    jobs = []
    for c in chunks:
        for m in models:
            if c["chunk_id"] not in done_map[m]:
                jobs.append((c, m))

    print(f"Total chunk terpilih : {len(chunks)}")
    print(f"Model aktif          : {models}")
    print(f"Job baru diekstrak   : {len(jobs)} (concurrency={max_workers}, RPM<=25, TPM<=26000)")

    if not jobs:
        print("Semua job terpilih sudah ada di checkpoint. Gunakan --force untuk ekstrak ulang.")
        return

    stats = {
        m: {"ok": 0, "fail": 0, "triples": 0, "tokens": 0, "latency_sum": 0.0}
        for m in models
    }

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {pool.submit(extract_one, client, limiter, c, m): (c, m) for c, m in jobs}
        for fut in tqdm(as_completed(future_map), total=len(future_map), desc="Ekstraksi Dual-LLM"):
            res = fut.result()
            m = res["model"]
            with write_locks[m]:
                with open(out_files[m], "a", encoding="utf-8") as fo:
                    fo.write(json.dumps(res, ensure_ascii=False) + "\n")
            if res["parse_ok"]:
                stats[m]["ok"] += 1
                stats[m]["triples"] += res["triples_count"]
            else:
                stats[m]["fail"] += 1
            stats[m]["tokens"] += res["usage"]["total_tokens"]
            stats[m]["latency_sum"] += res["latency_seconds"]

    print("\n=== Ringkasan Ekstraksi ===")
    for m, st in stats.items():
        n = st["ok"] + st["fail"]
        avg_lat = round(st["latency_sum"] / n, 2) if n else 0
        print(
            f"  [{m}] OK={st['ok']} | Fail={st['fail']} | Total Triples={st['triples']} | "
            f"Total Tokens={st['tokens']:,} | Avg Latency={avg_lat}s"
        )
        print(f"    -> Checkpoint: {out_files[m]}")


if __name__ == "__main__":
    main()
