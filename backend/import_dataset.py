# -*- coding: utf-8 -*-
"""
Pipeline Konstruksi Knowledge Graph Tafsir Al-Qur'an -> Neo4j Lokal (Read-Before-Write)
=======================================================================================
Membaca dataset 50 ayat kauniyah (100% Tafsir Ringkas & Tafsir Tahlili asli Kemenag RI,
tanpa ringkasan AI), lalu membangun SATU Knowledge Graph terpadu di Neo4j secara
berurutan dengan mekanisme Read-Before-Write:

  1. Baca node (:Topik), (:Konsep), dan tipe relasi yang SUDAH ADA di Neo4j.
  2. Kirim Tafsir Tahlili + konteks graf eksisting ke Groq LLM (TANPA topic_hint lock!).
  3. Eksekusi Cypher MERGE ke Neo4j agar konsep/topik bersama otomatis menyatu.
  4. Catat telemetri lengkap (Entity Linking Recall, topik prediksi vs referensi,
     relasi dinamis, dan log Cypher) ke `backend/data/extraction_log.json`.

Cara menjalankan (dari folder backend/):
    python import_dataset.py --reset-neo4j                   # bangun ulang penuh 50 ayat
    python import_dataset.py --only 2:22,7:57,55:19,55:20    # uji subset ayat tertentu
    python import_dataset.py                                 # lanjutkan ayat yang belum masuk
    python import_dataset.py --force                         # ekstrak ulang semua ayat
    python import_dataset.py --dataset path/lain.json        # pakai dataset lain (umum)
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from groq_service import extract_knowledge_graph  # noqa: E402
from neo4j_service import (  # noqa: E402
    close_driver,
    ensure_schema,
    get_existing_graph_context,
    get_graph_summary,
    make_verse_ref,
    reset_database,
    upsert_verse_graph,
    verse_exists_in_neo4j,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATASET = os.path.join(BASE_DIR, "data", "quran_ayat_kauniyah_50_final.json")
EXTRACTION_LOG_FILE = os.path.join(BASE_DIR, "data", "extraction_log.json")


def clean_mojibake(text: str) -> str:
    """Rapikan beberapa artefak encoding copy-paste ringan tanpa mengubah isi Kemenag RI."""
    if not text:
        return ""
    replacements = {
        "ï‚±": "±",
        "â†’": "→",
        "â€“": "–",
        "â€”": "—",
        "â€œ": "“",
        "â€\x9d": "”",
        "â€™": "’",
        "An-Naá¸¥l": "An-Nahl",
        "Al-Qaá¹£aá¹£": "Al-Qasas",
    }
    out = text
    for bad, good in replacements.items():
        out = out.replace(bad, good)
    # Rapikan teks tafsir_ringkas yang terduplikasi persis 2x (jika ada)
    stripped = out.strip()
    half = len(stripped) // 2
    if len(stripped) > 120:
        first_half = stripped[:half].strip()
        second_half = stripped[half:].strip()
        if first_half and second_half.startswith(first_half[:60]) and first_half == second_half:
            out = first_half
    return re.sub(r"[ \t]+", " ", out).strip()


def sanitize_item(item: dict) -> dict:
    cleaned = dict(item)
    for field in ("surah_name", "translation", "tafsir_ringkas", "tafsir_tahlili"):
        if field in cleaned and isinstance(cleaned[field], str):
            cleaned[field] = clean_mojibake(cleaned[field])
    return cleaned


def load_dataset(path: str) -> list[dict]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Dataset tidak ditemukan: {path}")
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return [sanitize_item(d) for d in raw]


def load_existing_log() -> list[dict]:
    if os.path.exists(EXTRACTION_LOG_FILE):
        try:
            with open(EXTRACTION_LOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return []


def save_extraction_log(entries: list[dict]) -> None:
    os.makedirs(os.path.dirname(EXTRACTION_LOG_FILE), exist_ok=True)
    with open(EXTRACTION_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)


def parse_only(value: str | None) -> set[tuple[int, int]] | None:
    if not value:
        return None
    result = set()
    for part in value.split(","):
        s, a = part.strip().split(":")
        result.add((int(s), int(a)))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Bangun SATU Knowledge Graph Terpadu dari Tafsir Tahlili Kemenag RI -> Neo4j"
    )
    parser.add_argument("--dataset", type=str, default=DEFAULT_DATASET, help="Path file JSON dataset tafsir")
    parser.add_argument("--reset-neo4j", action="store_true", help="Kosongkan seluruh graf Neo4j & log sebelum mulai")
    parser.add_argument("--force", action="store_true", help="Ekstrak ulang ayat meskipun sudah ada di Neo4j")
    parser.add_argument("--only", type=str, default=None, help="Proses ayat tertentu saja, misal: 2:22,7:57,55:19,55:20")
    parser.add_argument("--limit", type=int, default=None, help="Batasi jumlah ayat yang diproses")
    parser.add_argument("--delay", type=float, default=1.5, help="Jeda antar panggilan Groq (detik)")
    args = parser.parse_args()

    print("=" * 72)
    print("  KONSTRUKSI KNOWLEDGE GRAPH TERPADU (TAFSIR TAHLILI -> NEO4J)")
    print("  Mode: Umum (Domain-Agnostic) + Read-Before-Write Entity Linking")
    print("=" * 72)

    dataset = load_dataset(args.dataset)
    only = parse_only(args.only)
    if only:
        dataset = [d for d in dataset if (int(d["surah_number"]), int(d["ayah_number"])) in only]
    if args.limit:
        dataset = dataset[: args.limit]

    print(f"[*] Dataset   : {os.path.basename(args.dataset)} ({len(dataset)} ayat akan diproses)")

    if args.reset_neo4j:
        removed = reset_database()
        log_entries: list[dict] = []
        save_extraction_log(log_entries)
        print(f"[*] Reset     : {removed} node lama dihapus dari Neo4j; extraction_log.json dikosongkan.")
    else:
        ensure_schema()
        log_entries = load_existing_log()

    log_by_ref = {e["ref"]: e for e in log_entries if isinstance(e, dict) and e.get("ref")}

    ok, skipped, failed = 0, 0, []
    linked_count = 0

    try:
        for i, item in enumerate(dataset, 1):
            ref = make_verse_ref(
                int(item["surah_number"]),
                int(item["ayah_number"]),
                int(item["ayah_end"]) if item.get("ayah_end") else None,
            )
            label = f"QS. {item['surah_name']}: {item['ayah_number']}"
            if item.get("ayah_end"):
                label += f"-{item['ayah_end']}"
            ref_topic = item.get("topic", "-")

            print(f"\n[{i}/{len(dataset)}] {label} (Ref Ground-Truth Topik: {ref_topic})")

            if not args.force and verse_exists_in_neo4j(ref):
                print("    -> Sudah ada di Neo4j, dilewati (pakai --force untuk ekstrak ulang)")
                skipped += 1
                continue

            # 1. READ-BEFORE-WRITE: Baca node & relasi eksisting di Neo4j
            existing_ctx = get_existing_graph_context(max_concepts=200)
            n_ex_t = len(existing_ctx["topics"])
            n_ex_c = len(existing_ctx["concepts"])
            print(f"    -> Read-Before-Write Neo4j: {n_ex_t} Topik eksisting, {n_ex_c} Konsep eksisting")

            # 2. Ekstrak 100% dari tafsir_tahlili (TANPA mengirim item['topic']!)
            tahlili = (item.get("tafsir_tahlili") or "").strip()
            if not tahlili:
                print("    [LEWATI] tafsir_tahlili kosong.")
                failed.append(label)
                continue

            verse_hint_clean = {
                "surah_number": item["surah_number"],
                "ayah_number": item["ayah_number"],
                "ayah_end": item.get("ayah_end"),
                "surah_name": item.get("surah_name"),
                "arab": item.get("arab", ""),
                "transliteration": item.get("transliteration", ""),
                "translation": item.get("translation", ""),
            }

            try:
                t0 = time.time()
                extracted = extract_knowledge_graph(
                    tafsir_tahlili=tahlili,
                    verse_hint=verse_hint_clean,
                    existing_graph=existing_ctx,
                )
                res = upsert_verse_graph(item, extracted)
                elapsed = round(time.time() - t0, 2)
                ok += 1
                if res["linked_to_existing_graph"]:
                    linked_count += 1

                print(
                    f"    -> Sukses ({elapsed}s) | Topik LLM: {extracted.topics} | "
                    f"Node: {res['nodes_count']} | Edge: {res['edges_saved']}"
                )
                print(
                    f"    -> Entity Linking: Topik tercantol={res['linked_existing_topics']} | "
                    f"Konsep tercantol={res['linked_existing_concepts']} | "
                    f"Konsep baru={len(res['new_concepts_created'])}"
                )
                print(f"    -> Relasi dipakai: {res['relations_used']}")

                log_record = {
                    "order_index": i,
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "ref": ref,
                    "surah_number": int(item["surah_number"]),
                    "ayah_number": int(item["ayah_number"]),
                    "ayah_end": int(item["ayah_end"]) if item.get("ayah_end") else None,
                    "surah_name": item.get("surah_name"),
                    "reference_topic": ref_topic,
                    "predicted_topics": extracted.topics,
                    "main_object": extracted.main_object,
                    "existing_topics_before": n_ex_t,
                    "existing_concepts_before": n_ex_c,
                    "llm_reported_reused": extracted.existing_nodes_reused,
                    "linked_existing_topics": res["linked_existing_topics"],
                    "new_topics_created": res["new_topics_created"],
                    "linked_existing_concepts": res["linked_existing_concepts"],
                    "new_concepts_created": res["new_concepts_created"],
                    "linked_to_existing_graph": res["linked_to_existing_graph"],
                    "nodes_count": res["nodes_count"],
                    "edges_saved": res["edges_saved"],
                    "relations_used": res["relations_used"],
                    "nodes": [n.model_dump() for n in extracted.nodes],
                    "edges": [e.model_dump() for e in extracted.edges],
                    "cypher_log": res["cypher_log"],
                    "elapsed_sec": elapsed,
                }
                log_by_ref[ref] = log_record
                save_extraction_log(list(log_by_ref.values()))

            except Exception as e:
                print(f"    [GAGAL] {label}: {e}")
                failed.append(f"{label} ({e})")

            if i < len(dataset):
                time.sleep(args.delay)

        summary = get_graph_summary()
        print("\n" + "=" * 72)
        print(f"  SELESAI | Sukses: {ok} | Dilewati: {skipped} | Gagal: {len(failed)}")
        print(f"  Ayat tercantol ke graf eksisting (run ini): {linked_count}/{ok}")
        print(
            f"  STATUS NEO4J TERKINI -> Tafsir: {summary.get('total_verses', 0)} | "
            f"Topik: {summary.get('total_topics', 0)} | "
            f"Konsep: {summary.get('total_concepts', 0)} "
            f"(Shared antar-ayat: {summary.get('shared_concepts', 0)}) | "
            f"Total Relasi: {summary.get('total_edges', 0)}"
        )
        print(f"  Log disimpan di: {EXTRACTION_LOG_FILE}")
        if failed:
            print("  Daftar ayat gagal:")
            for f in failed:
                print(f"   - {f}")
        print("=" * 72)
    finally:
        close_driver()


if __name__ == "__main__":
    main()
