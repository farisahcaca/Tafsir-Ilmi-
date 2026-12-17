"""
Tahap 5 — Ekspor Quranic Tafsir Knowledge Graph Dataset ke 4 Format Final:
  1. JSONL  : output/final/quran_tafsir_kg.jsonl
  2. CSV    : output/final/csv/nodes_*.csv & edges_all.csv
  3. RDF    : output/final/quran_tafsir_kg.ttl (Turtle via rdflib)
  4. Neo4j  : output/final/import_neo4j_6236.py (batch UNWIND Cypher importer)

Mengikuti skema 5 simpul inti: (:Ayat), (:Tafsir), (:Entitas), (:Konsep), (:Bukti).

Contoh pemakaian:
  python 05_export_kg_formats.py --only-extracted
  python 05_export_kg_formats.py
"""

import argparse
import csv
import hashlib
import json
import os
import re
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_IN = os.path.join(BASE_DIR, "Dataset_KG_Quran_6236.jsonl")
UNITS_IN = os.path.join(BASE_DIR, "output", "02_tafsir_units.jsonl")
VALIDATED_IN = os.path.join(BASE_DIR, "output", "04_validated_triples.jsonl")

FINAL_DIR = os.path.join(BASE_DIR, "output", "final")
CSV_DIR = os.path.join(FINAL_DIR, "csv")
JSONL_OUT = os.path.join(FINAL_DIR, "quran_tafsir_kg.jsonl")
TTL_OUT = os.path.join(FINAL_DIR, "quran_tafsir_kg.ttl")
NEO4J_SCRIPT_OUT = os.path.join(FINAL_DIR, "import_neo4j_6236.py")


def is_concept_type(node_type: str) -> bool:
    t = (node_type or "").lower()
    return any(k in t for k in ("concept", "konsep", "attribute", "sifat", "value", "nilai", "theme", "topik", "law", "hukum", "action", "perbuatan"))


def safe_uri(ns: Namespace, prefix: str, key: str) -> URIRef:
    slug = re.sub(r"[^a-zA-Z0-9_:-]+", "_", key.strip())[:80]
    return ns[f"{prefix}/{quote(slug)}"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Tahap 5: Ekspor 4 Format Knowledge Graph")
    parser.add_argument(
        "--only-extracted",
        action="store_true",
        help="Ekspor hanya surah yang sudah memiliki hasil ekstraksi (cocok untuk uji sampel)",
    )
    args = parser.parse_args()

    os.makedirs(CSV_DIR, exist_ok=True)

    triples = []
    if os.path.exists(VALIDATED_IN):
        with open(VALIDATED_IN, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    triples.append(json.loads(line))

    extracted_surahs = {int(t["surah_number"]) for t in triples if t.get("surah_number")}

    ayat_nodes = []
    with open(DATASET_IN, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if args.only_extracted and extracted_surahs and int(r["surah_number"]) not in extracted_surahs:
                continue
            ayat_nodes.append(
                {
                    "ref": f"{r['surah_number']}:{r['ayah_number']}",
                    "surah_number": int(r["surah_number"]),
                    "surah_name": r["surah_name"],
                    "ayah_number": int(r["ayah_number"]),
                    "juz": r.get("juz"),
                    "location": r.get("location", ""),
                    "arab": r.get("arab", ""),
                    "transliteration": r.get("transliteration", ""),
                    "translation": r.get("translation", ""),
                    "tafsir_ringkas": r.get("tafsir_ringkas", ""),
                }
            )

    tafsir_nodes = []
    with open(UNITS_IN, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            u = json.loads(line)
            if args.only_extracted and extracted_surahs and int(u["surah_number"]) not in extracted_surahs:
                continue
            tafsir_nodes.append(
                {
                    "unit_id": u["unit_id"],
                    "surah_number": int(u["surah_number"]),
                    "surah_name": u["surah_name"],
                    "ayah_start": int(u["ayah_start"]),
                    "ayah_end": int(u["ayah_end"]),
                    "ayah_numbers": u["ayah_numbers"],
                    "tafsir_tahlili": u["tafsir_tahlili"],
                    "source": u["tafsir_source"],
                }
            )

    entitas_map: dict[str, dict] = {}
    konsep_map: dict[str, dict] = {}
    bukti_map: dict[str, dict] = {}
    edges: list[dict] = []

    # Relasi (:Ayat)-[:MEMILIKI_TAFSIR]->(:Tafsir)
    for t in tafsir_nodes:
        for a_num in t["ayah_numbers"]:
            edges.append(
                {
                    "source_label": "Ayat",
                    "source_id": f"{t['surah_number']}:{a_num}",
                    "relation": "MEMILIKI_TAFSIR",
                    "target_label": "Tafsir",
                    "target_id": t["unit_id"],
                    "agreement_status": "official_kemenag",
                    "evidence_id": "",
                }
            )

    # Bangun node Entitas, Konsep, Bukti & relasi semantik dari validated triples
    for tr in triples:
        uid = tr["unit_id"]
        s_is_konsep = is_concept_type(tr["subject_type"])
        o_is_konsep = is_concept_type(tr["object_type"])

        s_label_type = "Konsep" if s_is_konsep else "Entitas"
        o_label_type = "Konsep" if o_is_konsep else "Entitas"
        s_store = konsep_map if s_is_konsep else entitas_map
        o_store = konsep_map if o_is_konsep else entitas_map

        for store, key, label, ntype in (
            (s_store, tr["subject_key"], tr["subject"], tr["subject_type"]),
            (o_store, tr["object_key"], tr["object"], tr["object_type"]),
        ):
            if key not in store:
                store[key] = {"key": key, "label": label, "type": ntype, "verse_refs": set()}
            store[key]["verse_refs"].add(uid)

        ev_id = ""
        ev_quote = tr.get("evidence_quote", "").strip()
        if ev_quote:
            ev_id = "ev_" + hashlib.md5(f"{uid}|{ev_quote}".encode("utf-8")).hexdigest()[:12]
            if ev_id not in bukti_map:
                bukti_map[ev_id] = {
                    "id": ev_id,
                    "quote": ev_quote,
                    "unit_id": uid,
                    "surah_number": tr["surah_number"],
                    "ayah_label": tr["ayah_label"],
                    "tafsir_source": tr["tafsir_source"],
                    "verified": bool(tr["evidence_verified"]),
                }
            edges.append(
                {
                    "source_label": "Tafsir",
                    "source_id": uid,
                    "relation": "DIDUKUNG_BUKTI",
                    "target_label": "Bukti",
                    "target_id": ev_id,
                    "agreement_status": tr["model_agreement"],
                    "evidence_id": ev_id,
                }
            )
            for a_num in tr.get("ayah_numbers") or []:
                edges.append(
                    {
                        "source_label": "Ayat",
                        "source_id": f"{tr['surah_number']}:{a_num}",
                        "relation": "MEMILIKI_BUKTI",
                        "target_label": "Bukti",
                        "target_id": ev_id,
                        "agreement_status": tr["model_agreement"],
                        "evidence_id": ev_id,
                    }
                )

        edges.append(
            {
                "source_label": "Tafsir",
                "source_id": uid,
                "relation": "MEMBAHAS_KONSEP" if s_is_konsep else "MENGANDUNG_ENTITAS",
                "target_label": s_label_type,
                "target_id": tr["subject_key"],
                "agreement_status": tr["model_agreement"],
                "evidence_id": ev_id,
            }
        )
        edges.append(
            {
                "source_label": s_label_type,
                "source_id": tr["subject_key"],
                "relation": tr["predicate"],
                "target_label": o_label_type,
                "target_id": tr["object_key"],
                "agreement_status": tr["model_agreement"],
                "evidence_id": ev_id,
            }
        )

    entitas_list = [{**v, "verse_refs": sorted(v["verse_refs"])} for v in entitas_map.values()]
    konsep_list = [{**v, "verse_refs": sorted(v["verse_refs"])} for v in konsep_map.values()]
    bukti_list = list(bukti_map.values())

    # 1. Ekspor JSONL
    with open(JSONL_OUT, "w", encoding="utf-8") as fj:
        for tr in triples:
            fj.write(json.dumps(tr, ensure_ascii=False) + "\n")

    # 2. Ekspor CSV (nodes & edges)
    def write_csv(filename: str, rows: list[dict], fieldnames: list[str]) -> None:
        with open(os.path.join(CSV_DIR, filename), "w", encoding="utf-8-sig", newline="") as fc:
            w = csv.DictWriter(fc, fieldnames=fieldnames)
            w.writeheader()
            for r in rows:
                out = {k: (";".join(map(str, r[k])) if isinstance(r.get(k), list) else r.get(k, "")) for k in fieldnames}
                w.writerow(out)

    write_csv("nodes_ayat.csv", ayat_nodes, ["ref", "surah_number", "surah_name", "ayah_number", "juz", "location", "translation"])
    write_csv("nodes_tafsir.csv", tafsir_nodes, ["unit_id", "surah_number", "surah_name", "ayah_start", "ayah_end", "source"])
    write_csv("nodes_entitas.csv", entitas_list, ["key", "label", "type", "verse_refs"])
    write_csv("nodes_konsep.csv", konsep_list, ["key", "label", "type", "verse_refs"])
    write_csv("nodes_bukti.csv", bukti_list, ["id", "unit_id", "surah_number", "ayah_label", "verified", "quote"])
    write_csv("edges_all.csv", edges, ["source_label", "source_id", "relation", "target_label", "target_id", "agreement_status", "evidence_id"])

    # 3. Ekspor RDF Turtle (.ttl)
    g = Graph()
    QKG = Namespace("http://quran-tafsir-kg.id/resource/")
    QONT = Namespace("http://quran-tafsir-kg.id/ontology#")
    g.bind("qkg", QKG)
    g.bind("qont", QONT)

    for a in ayat_nodes:
        uri = safe_uri(QKG, "ayat", a["ref"])
        g.add((uri, RDF.type, QONT.Ayat))
        g.add((uri, RDFS.label, Literal(f"QS. {a['surah_name']}: {a['ayah_number']}")))
    for t in tafsir_nodes:
        uri = safe_uri(QKG, "tafsir", t["unit_id"])
        g.add((uri, RDF.type, QONT.Tafsir))
        g.add((uri, RDFS.label, Literal(f"Tafsir QS. {t['surah_name']}: {t['ayah_start']}-{t['ayah_end']}")))
    for e in entitas_list:
        uri = safe_uri(QKG, "entitas", e["key"])
        g.add((uri, RDF.type, QONT.Entitas))
        g.add((uri, RDFS.label, Literal(e["label"])))
    for k in konsep_list:
        uri = safe_uri(QKG, "konsep", k["key"])
        g.add((uri, RDF.type, QONT.Konsep))
        g.add((uri, RDFS.label, Literal(k["label"])))
    for b in bukti_list:
        uri = safe_uri(QKG, "bukti", b["id"])
        g.add((uri, RDF.type, QONT.Bukti))
        g.add((uri, QONT.quote, Literal(b["quote"])))
    for ed in edges:
        s_uri = safe_uri(QKG, ed["source_label"].lower(), ed["source_id"])
        t_uri = safe_uri(QKG, ed["target_label"].lower(), ed["target_id"])
        p_uri = QONT[re.sub(r"[^A-Za-z0-9_]", "_", ed["relation"])]
        g.add((s_uri, p_uri, t_uri))

    g.serialize(destination=TTL_OUT, format="turtle")

    # 4. Generate skrip import Neo4j batch UNWIND
    neo4j_code = '''"""
Skrip Impor Batch UNWIND ke Neo4j Desktop (5 Simpul: Ayat, Tafsir, Entitas, Konsep, Bukti).
Pastikan Neo4j Desktop aktif sebelum menjalankan skrip ini:
  python output/final/import_neo4j_6236.py
"""
import csv
import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, "..", "..", ".env"))
CSV_DIR = os.path.join(BASE, "csv")

URI = os.getenv("NEO4J_URI", "neo4j://127.0.0.1:7687")
USER = os.getenv("NEO4J_USERNAME", "neo4j")
PASS = os.getenv("NEO4J_PASSWORD", "caca@2005")
DB = os.getenv("NEO4J_DATABASE", "neo4j")


def read_csv(name):
    with open(os.path.join(CSV_DIR, name), "r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    driver = GraphDatabase.driver(URI, auth=(USER, PASS))
    with driver.session(database=DB) as s:
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (a:Ayat) REQUIRE a.ref IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (t:Tafsir) REQUIRE t.unit_id IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (e:Entitas) REQUIRE e.key IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (k:Konsep) REQUIRE k.key IS UNIQUE")
        s.run("CREATE CONSTRAINT IF NOT EXISTS FOR (b:Bukti) REQUIRE b.id IS UNIQUE")

        s.run("UNWIND $rows AS r MERGE (a:Ayat {ref: r.ref}) SET a += r", rows=read_csv("nodes_ayat.csv"))
        s.run("UNWIND $rows AS r MERGE (t:Tafsir {unit_id: r.unit_id}) SET t += r", rows=read_csv("nodes_tafsir.csv"))
        s.run("UNWIND $rows AS r MERGE (e:Entitas {key: r.key}) SET e += r", rows=read_csv("nodes_entitas.csv"))
        s.run("UNWIND $rows AS r MERGE (k:Konsep {key: r.key}) SET k += r", rows=read_csv("nodes_konsep.csv"))
        s.run("UNWIND $rows AS r MERGE (b:Bukti {id: r.id}) SET b += r", rows=read_csv("nodes_bukti.csv"))

        edges = read_csv("edges_all.csv")
        id_field = {"Ayat": "ref", "Tafsir": "unit_id", "Entitas": "key", "Konsep": "key", "Bukti": "id"}
        grouped = {}
        for ed in edges:
            k = (ed["source_label"], ed["relation"], ed["target_label"])
            grouped.setdefault(k, []).append(ed)
        for (sl, rel, tl), batch in grouped.items():
            sf, tf = id_field[sl], id_field[tl]
            cypher = f"UNWIND $rows AS r MATCH (s:{sl} {{{sf}: r.source_id}}) MATCH (t:{tl} {{{tf}: r.target_id}}) MERGE (s)-[x:`{rel}`]->(t) SET x.agreement_status = r.agreement_status, x.evidence_id = r.evidence_id"
            s.run(cypher, rows=batch)
    driver.close()
    print("Impor batch Neo4j selesai!")


if __name__ == "__main__":
    main()
'''
    with open(NEO4J_SCRIPT_OUT, "w", encoding="utf-8") as fn:
        fn.write(neo4j_code)

    print("=== Tahap 5: Ekspor 4 Format Selesai ===")
    print(f"  Nodes  : Ayat={len(ayat_nodes)} | Tafsir={len(tafsir_nodes)} | Entitas={len(entitas_list)} | Konsep={len(konsep_list)} | Bukti={len(bukti_list)}")
    print(f"  Edges  : {len(edges)}")
    print(f"  1. JSONL : {JSONL_OUT}")
    print(f"  2. CSV   : {CSV_DIR}")
    print(f"  3. RDF   : {TTL_OUT} ({len(g)} RDF triples)")
    print(f"  4. Neo4j : {NEO4J_SCRIPT_OUT}")


if __name__ == "__main__":
    main()
