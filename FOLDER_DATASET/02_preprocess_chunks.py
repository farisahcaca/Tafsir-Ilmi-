"""
Tahap 2 — Preprocessing, Deduplikasi Unit Tafsir Tahlili, & Sentence-Aware Chunking.

Input : Dataset_KG_Quran_6236.jsonl (114 surah / 6.236 ayat resmi Kemenag RI)
Output:
  - output/02_tafsir_units.jsonl       (unit tafsir_tahlili unik, menggabungkan ayat dengan teks tafsir identik)
  - output/02_tafsir_chunks.jsonl      (chunk berbasis kalimat utuh 1.800–2.400 karakter, siap ekstrak Dual-LLM)
  - output/02_preprocess_summary.json  (ringkasan statistik preprocessing)
"""

import hashlib
import json
import os
import re
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_JSONL = os.path.join(BASE_DIR, "Dataset_KG_Quran_6236.jsonl")
OUT_DIR = os.path.join(BASE_DIR, "output")
UNITS_OUT = os.path.join(OUT_DIR, "02_tafsir_units.jsonl")
CHUNKS_OUT = os.path.join(OUT_DIR, "02_tafsir_chunks.jsonl")
SUMMARY_OUT = os.path.join(OUT_DIR, "02_preprocess_summary.json")

TARGET_MIN_CHARS = 1800
TARGET_MAX_CHARS = 2400
TAFSIR_SOURCE_LABEL = "Tafsir Tahlili Kementerian Agama RI (quran.kemenag.go.id)"


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    """Memecah teks menjadi kalimat utuh dengan menjaga batas paragraf."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    sentences: list[str] = []
    for p in paragraphs:
        # Pecah pada akhir kalimat (. ! ?) yang diikuti spasi + huruf besar/angka/kutip
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“‘(\[])', p)
        for part in parts:
            s = part.strip()
            if s:
                sentences.append(s)
    return sentences


def sentence_aware_chunk(text: str, min_chars: int = TARGET_MIN_CHARS, max_chars: int = TARGET_MAX_CHARS) -> list[str]:
    """
    Membagi teks panjang menjadi potongan 1.800–2.400 karakter berbasis kalimat utuh.
    Jika panjang teks <= max_chars, tetap 1 chunk utuh.
    """
    if len(text) <= max_chars:
        return [text]

    sentences = split_sentences(text)
    if not sentences:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for sent in sentences:
        sent_len = len(sent)
        if current and (current_len + 1 + sent_len) > max_chars and current_len >= min_chars:
            chunks.append(" ".join(current))
            current = [sent]
            current_len = sent_len
        elif current and (current_len + 1 + sent_len) > max_chars + 300:
            chunks.append(" ".join(current))
            current = [sent]
            current_len = sent_len
        else:
            current.append(sent)
            current_len += (1 if current_len else 0) + sent_len

    if current:
        tail = " ".join(current)
        # Jika sisa terakhir terlalu pendek (< 600 karakter) dan bisa digabung ke chunk sebelumnya tanpa terlalu besar
        if chunks and len(tail) < 600 and len(chunks[-1]) + 1 + len(tail) <= max_chars + 450:
            chunks[-1] = chunks[-1] + " " + tail
        else:
            chunks.append(tail)

    return chunks


def format_ayah_label(ayah_numbers: list[int]) -> str:
    if len(ayah_numbers) == 1:
        return str(ayah_numbers[0])
    # Cek apakah berurutan
    if ayah_numbers[-1] - ayah_numbers[0] + 1 == len(ayah_numbers):
        return f"{ayah_numbers[0]}-{ayah_numbers[-1]}"
    return ",".join(str(a) for a in ayah_numbers)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    if not os.path.exists(INPUT_JSONL):
        raise FileNotFoundError(f"Dataset tidak ditemukan: {INPUT_JSONL}")

    records = []
    with open(INPUT_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    # Deduplikasi tafsir_tahlili identik dalam surah yang sama
    units_by_key: dict[tuple[int, str], dict] = {}
    unit_order: list[tuple[int, str]] = []

    for rec in records:
        s_num = int(rec["surah_number"])
        a_num = int(rec["ayah_number"])
        tahlili = normalize_text(rec.get("tafsir_tahlili", ""))
        text_hash = hashlib.md5(tahlili.encode("utf-8")).hexdigest()
        key = (s_num, text_hash)

        if key not in units_by_key:
            units_by_key[key] = {
                "surah_number": s_num,
                "surah_name": rec["surah_name"],
                "ayah_numbers": [a_num],
                "juz": rec.get("juz"),
                "location": rec.get("location"),
                "topic_initial": rec.get("topic", "Umum"),
                "tafsir_source": TAFSIR_SOURCE_LABEL,
                "tafsir_tahlili": tahlili,
                "char_len": len(tahlili),
            }
            unit_order.append(key)
        else:
            units_by_key[key]["ayah_numbers"].append(a_num)

    units = []
    chunks = []
    multi_ayat_units = 0
    chunked_units = 0

    for key in unit_order:
        u = units_by_key[key]
        u["ayah_numbers"].sort()
        ayah_label = format_ayah_label(u["ayah_numbers"])
        unit_id = f"{u['surah_number']}:{ayah_label}"
        u["unit_id"] = unit_id
        u["ayah_start"] = u["ayah_numbers"][0]
        u["ayah_end"] = u["ayah_numbers"][-1]
        u["ayah_label"] = ayah_label
        if len(u["ayah_numbers"]) > 1:
            multi_ayat_units += 1

        unit_chunks = sentence_aware_chunk(u["tafsir_tahlili"])
        u["total_chunks"] = len(unit_chunks)
        if len(unit_chunks) > 1:
            chunked_units += 1
        units.append(u)

        for idx, c_text in enumerate(unit_chunks, start=1):
            chunks.append(
                {
                    "chunk_id": f"{unit_id}#c{idx}",
                    "unit_id": unit_id,
                    "chunk_index": idx,
                    "total_chunks": len(unit_chunks),
                    "surah_number": u["surah_number"],
                    "surah_name": u["surah_name"],
                    "ayah_start": u["ayah_start"],
                    "ayah_end": u["ayah_end"],
                    "ayah_numbers": u["ayah_numbers"],
                    "ayah_label": ayah_label,
                    "tafsir_source": u["tafsir_source"],
                    "tafsir_text": c_text,
                    "char_len": len(c_text),
                }
            )

    with open(UNITS_OUT, "w", encoding="utf-8") as fu:
        for u in units:
            fu.write(json.dumps(u, ensure_ascii=False) + "\n")

    with open(CHUNKS_OUT, "w", encoding="utf-8") as fc:
        for c in chunks:
            fc.write(json.dumps(c, ensure_ascii=False) + "\n")

    char_lens = [c["char_len"] for c in chunks]
    surah_chunk_counts = defaultdict(int)
    for c in chunks:
        surah_chunk_counts[c["surah_number"]] += 1

    summary = {
        "total_verses_input": len(records),
        "unique_tafsir_units": len(units),
        "deduplicated_verses_saved": len(records) - len(units),
        "multi_ayat_units": multi_ayat_units,
        "total_chunks": len(chunks),
        "units_split_into_multiple_chunks": chunked_units,
        "chunk_char_min": min(char_lens) if char_lens else 0,
        "chunk_char_avg": round(sum(char_lens) / len(char_lens), 1) if char_lens else 0,
        "chunk_char_max": max(char_lens) if char_lens else 0,
        "surah_1_chunks": surah_chunk_counts[1],
    }

    with open(SUMMARY_OUT, "w", encoding="utf-8") as fs:
        json.dump(summary, fs, ensure_ascii=False, indent=2)

    print("=== Tahap 2: Preprocessing & Chunking Selesai ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print(f"Output units : {UNITS_OUT}")
    print(f"Output chunks: {CHUNKS_OUT}")


if __name__ == "__main__":
    main()
