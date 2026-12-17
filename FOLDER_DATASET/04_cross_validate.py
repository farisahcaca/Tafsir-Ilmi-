"""
Tahap 4 — Cross-Model Validation (Qwen4-35B vs Gemma4-31B),
Entity Alignment, Evidence Verification (Anti-Halusinasi), & Lembar Validasi Pakar Tafsir.

Input :
  - output/02_tafsir_chunks.jsonl
  - output/03_extracted_qwen4-35b.jsonl
  - output/03_extracted_gemma4-31b.jsonl
Output:
  - output/04_validated_triples.jsonl     (seluruh triple tervalidasi & ter-align)
  - output/04_validation_report.json      (laporan kuantitatif siap Bab IV Skripsi)
  - output/04_sampel_validasi_pakar.csv   (CSV sampel untuk validasi pakar tafsir)
"""

import csv
import json
import os
import re
import unicodedata
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output")
CHUNKS_IN = os.path.join(OUT_DIR, "02_tafsir_chunks.jsonl")
QWEN_IN = os.path.join(OUT_DIR, "03_extracted_qwen4-35b.jsonl")
GEMMA_IN = os.path.join(OUT_DIR, "03_extracted_gemma4-31b.jsonl")

VALIDATED_OUT = os.path.join(OUT_DIR, "04_validated_triples.jsonl")
REPORT_OUT = os.path.join(OUT_DIR, "04_validation_report.json")
EXPERT_CSV_OUT = os.path.join(OUT_DIR, "04_sampel_validasi_pakar.csv")

ENTITY_ALIASES = {
    "allah swt": "Allah",
    "allah subhanahu wa ta'ala": "Allah",
    "allah ta'ala": "Allah",
    "tuhan": "Allah",
    "nabi muhammad saw": "Nabi Muhammad",
    "rasulullah saw": "Nabi Muhammad",
    "rasulullah": "Nabi Muhammad",
    "al-qur'an": "Al-Qur'an",
    "alquran": "Al-Qur'an",
    "al quran": "Al-Qur'an",
}


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_for_match(text: str) -> str:
    txt = strip_accents((text or "").lower())
    txt = re.sub(r"[^a-z0-9\s]", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def normalize_entity(label: str) -> tuple[str, str]:
    """Mengembalikan (canonical_label, canonical_key) untuk entity alignment."""
    raw = re.sub(r"\s+", " ", (label or "").strip())
    key = normalize_for_match(raw)
    if key in ENTITY_ALIASES:
        canon = ENTITY_ALIASES[key]
        return canon, normalize_for_match(canon)
    return raw, key


def normalize_predicate(pred: str) -> str:
    p = normalize_for_match(pred).upper().replace(" ", "_")
    return p or "BERKAITAN_DENGAN"


def verify_evidence(evidence: str, source_text: str) -> bool:
    """Anti-halusinasi: cek exact substring atau token overlap >= 0.75 terhadap teks asli Kemenag."""
    ev_norm = normalize_for_match(evidence)
    src_norm = normalize_for_match(source_text)
    if not ev_norm or len(ev_norm) < 8:
        return False
    if ev_norm in src_norm:
        return True
    ev_tokens = [t for t in ev_norm.split() if len(t) > 2]
    if not ev_tokens:
        return False
    src_set = set(src_norm.split())
    overlap = sum(1 for t in ev_tokens if t in src_set) / len(ev_tokens)
    return overlap >= 0.75


def load_model_results(path: str) -> dict[str, dict]:
    by_chunk: dict[str, dict] = {}
    if not os.path.exists(path):
        return by_chunk
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if rec.get("parse_ok") and rec.get("chunk_id"):
                    by_chunk[rec["chunk_id"]] = rec
            except Exception:
                pass
    return by_chunk


def main() -> None:
    chunks_map: dict[str, dict] = {}
    with open(CHUNKS_IN, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                c = json.loads(line)
                chunks_map[c["chunk_id"]] = c

    qwen_map = load_model_results(QWEN_IN)
    gemma_map = load_model_results(GEMMA_IN)
    all_chunk_ids = sorted(set(qwen_map.keys()) | set(gemma_map.keys()))

    validated_rows: list[dict] = []
    stats = {
        "chunks_with_qwen": len(qwen_map),
        "chunks_with_gemma": len(gemma_map),
        "chunks_with_both": len(set(qwen_map.keys()) & set(gemma_map.keys())),
        "qwen_raw_triples": 0,
        "gemma_raw_triples": 0,
        "qwen_evidence_verified": 0,
        "gemma_evidence_verified": 0,
        "agreed_high_confidence": 0,
        "qwen_only": 0,
        "gemma_only": 0,
        "total_unified_triples": 0,
    }

    for cid in all_chunk_ids:
        chunk = chunks_map.get(cid, {})
        src_text = chunk.get("tafsir_text", "")
        q_rec = qwen_map.get(cid)
        g_rec = gemma_map.get(cid)

        q_pairs: dict[tuple[str, str], dict] = {}
        if q_rec and q_rec.get("parsed"):
            for t in q_rec["parsed"].get("triples", []):
                if not isinstance(t, dict):
                    continue
                s_lbl, s_key = normalize_entity(t.get("subject", ""))
                o_lbl, o_key = normalize_entity(t.get("object", ""))
                if not s_key or not o_key:
                    continue
                ev = (t.get("evidence") or "").strip()
                ev_ok = verify_evidence(ev, src_text)
                stats["qwen_raw_triples"] += 1
                if ev_ok:
                    stats["qwen_evidence_verified"] += 1
                q_pairs[(s_key, o_key)] = {
                    "subject": s_lbl,
                    "subject_key": s_key,
                    "subject_type": (t.get("subject_type") or "Entitas").strip(),
                    "predicate": normalize_predicate(t.get("predicate", "")),
                    "predicate_raw": (t.get("predicate") or "").strip(),
                    "object": o_lbl,
                    "object_key": o_key,
                    "object_type": (t.get("object_type") or "Konsep").strip(),
                    "evidence": ev,
                    "evidence_verified": ev_ok,
                }

        g_pairs: dict[tuple[str, str], dict] = {}
        if g_rec and g_rec.get("parsed"):
            for t in g_rec["parsed"].get("triples", []):
                if not isinstance(t, dict):
                    continue
                s_lbl, s_key = normalize_entity(t.get("subject", ""))
                o_lbl, o_key = normalize_entity(t.get("object", ""))
                if not s_key or not o_key:
                    continue
                ev = (t.get("evidence") or "").strip()
                ev_ok = verify_evidence(ev, src_text)
                stats["gemma_raw_triples"] += 1
                if ev_ok:
                    stats["gemma_evidence_verified"] += 1
                g_pairs[(s_key, o_key)] = {
                    "subject": s_lbl,
                    "subject_key": s_key,
                    "subject_type": (t.get("subject_type") or "Entitas").strip(),
                    "predicate": normalize_predicate(t.get("predicate", "")),
                    "predicate_raw": (t.get("predicate") or "").strip(),
                    "object": o_lbl,
                    "object_key": o_key,
                    "object_type": (t.get("object_type") or "Konsep").strip(),
                    "evidence": ev,
                    "evidence_verified": ev_ok,
                }

        all_keys = set(q_pairs.keys()) | set(g_pairs.keys())
        for pair_key in sorted(all_keys):
            in_q = pair_key in q_pairs
            in_g = pair_key in g_pairs
            base = q_pairs[pair_key] if in_q else g_pairs[pair_key]
            ev_ok = (q_pairs[pair_key]["evidence_verified"] if in_q else False) or (
                g_pairs[pair_key]["evidence_verified"] if in_g else False
            )
            if in_q and in_g:
                agreement = "agreed" if ev_ok else "agreed_unverified"
                if ev_ok:
                    stats["agreed_high_confidence"] += 1
            elif in_q:
                agreement = "qwen_only"
                stats["qwen_only"] += 1
            else:
                agreement = "gemma_only"
                stats["gemma_only"] += 1

            validated_rows.append(
                {
                    "chunk_id": cid,
                    "unit_id": chunk.get("unit_id", ""),
                    "surah_number": chunk.get("surah_number"),
                    "surah_name": chunk.get("surah_name", ""),
                    "ayah_label": chunk.get("ayah_label", ""),
                    "ayah_numbers": chunk.get("ayah_numbers", []),
                    "tafsir_source": chunk.get("tafsir_source", ""),
                    "subject": base["subject"],
                    "subject_key": base["subject_key"],
                    "subject_type": base["subject_type"],
                    "predicate": base["predicate"],
                    "predicate_raw": base["predicate_raw"],
                    "object": base["object"],
                    "object_key": base["object_key"],
                    "object_type": base["object_type"],
                    "evidence_quote": base["evidence"],
                    "evidence_verified": ev_ok,
                    "model_agreement": agreement,
                }
            )

    stats["total_unified_triples"] = len(validated_rows)
    stats["qwen_evidence_rate_pct"] = (
        round(100.0 * stats["qwen_evidence_verified"] / stats["qwen_raw_triples"], 2)
        if stats["qwen_raw_triples"]
        else 0.0
    )
    stats["gemma_evidence_rate_pct"] = (
        round(100.0 * stats["gemma_evidence_verified"] / stats["gemma_raw_triples"], 2)
        if stats["gemma_raw_triples"]
        else 0.0
    )
    stats["inter_model_agreement_pct"] = (
        round(100.0 * stats["agreed_high_confidence"] / stats["total_unified_triples"], 2)
        if stats["total_unified_triples"]
        else 0.0
    )

    with open(VALIDATED_OUT, "w", encoding="utf-8") as fv:
        for row in validated_rows:
            fv.write(json.dumps(row, ensure_ascii=False) + "\n")

    with open(REPORT_OUT, "w", encoding="utf-8") as fr:
        json.dump(stats, fr, ensure_ascii=False, indent=2)

    # Ekspor CSV sampel validasi pakar tafsir (UTF-8 BOM agar rapi dibuka di Excel)
    with open(EXPERT_CSV_OUT, "w", encoding="utf-8-sig", newline="") as fc:
        writer = csv.writer(fc)
        writer.writerow(
            [
                "surah",
                "ayah",
                "triple",
                "evidence_quote",
                "evidence_verified",
                "model_agreement",
                "status_pakar",
                "catatan_pakar",
            ]
        )
        for r in validated_rows[:200]:
            triple_str = f"{r['subject']} --[{r['predicate']}]--> {r['object']}"
            writer.writerow(
                [
                    f"{r['surah_number']}. {r['surah_name']}",
                    r["ayah_label"],
                    triple_str,
                    r["evidence_quote"],
                    "YA" if r["evidence_verified"] else "TIDAK",
                    r["model_agreement"],
                    "",
                    "",
                ]
            )

    print("=== Tahap 4: Cross-Model Validation Selesai ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"Output validated : {VALIDATED_OUT}")
    print(f"Output report    : {REPORT_OUT}")
    print(f"Output CSV pakar : {EXPERT_CSV_OUT}")


if __name__ == "__main__":
    main()
