# -*- coding: utf-8 -*-
"""
Neo4j Service: Manajemen SATU Knowledge Graph Terpadu di Neo4j Lokal.
====================================================================
Menggantikan penyimpanan tabel `nodes`/`edges` Supabase dengan Graph Database
asli (Neo4j) sesuai revisi arsitektur skripsi:
1. Seluruh ayat menyatu dalam SATU graf besar yang saling terhubung melalui
   node (:Topik) dan (:Konsep) bersama (shared nodes via MERGE).
2. Mekanisme Read-Before-Write (`get_existing_graph_context`) membaca seluruh
   node & tipe relasi yang sudah ada di Neo4j sebelum LLM melakukan ekstraksi
   ayat baru, sehingga konsep/topik yang sama langsung dicantolkan (mencegah
   duplikasi/redundansi) dan dapat diukur Entity Linking Recall-nya.
3. Mendukung relasi dinamis sesuai isi tafsir (tidak dikunci 4 relasi),
   graf bercabang (multi-branch), serta tafsir multi-ayat (`ayah_end`).
"""

import logging
import re
from typing import Any
from neo4j import GraphDatabase, Driver
from config import settings
from models import ExtractedKnowledge

logging.getLogger("neo4j").setLevel(logging.ERROR)

_driver: Driver | None = None


def get_driver() -> Driver:
    global _driver
    if _driver is None:
        if not settings.is_neo4j_configured:
            raise RuntimeError("Konfigurasi Neo4j belum lengkap di backend/.env")
        _driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
        )
    return _driver


def close_driver() -> None:
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


def norm_key(text: str) -> str:
    """Normalisasi kunci unik untuk MERGE node agar tahan beda huruf kapital/spasi."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = re.sub(r"[^\w\s\-']", "", cleaned)
    return cleaned.strip()


def sanitize_relation(rel: str) -> str:
    """
    Sanitasi nama relasi dinamis dari LLM menjadi tipe relasi Cypher Neo4j yang valid
    (UPPER_SNAKE_CASE, hanya huruf/angka/underscore, tanpa titik dua di depan).
    """
    raw = (rel or "").strip().lstrip(":")
    raw = re.sub(r"[\s\-/]+", "_", raw)
    raw = re.sub(r"[^A-Za-z0-9_]", "", raw)
    raw = re.sub(r"_+", "_", raw).strip("_").upper()
    if not raw or raw[0].isdigit():
        return "BERKAITAN_DENGAN"
    # Batasi panjang wajar agar tetap bersih di visualisasi
    parts = raw.split("_")[:4]
    return "_".join(parts)


def make_verse_ref(surah_number: int, ayah_number: int, ayah_end: int | None = None) -> str:
    if ayah_end and ayah_end > ayah_number:
        return f"{surah_number}:{ayah_number}-{ayah_end}"
    return f"{surah_number}:{ayah_number}"


def ensure_schema() -> None:
    """Buat constraint keunikan node utama di Neo4j (idempoten)."""
    driver = get_driver()
    constraints = [
        "CREATE CONSTRAINT tafsir_ref_unique IF NOT EXISTS FOR (t:Tafsir) REQUIRE t.ref IS UNIQUE",
        "CREATE CONSTRAINT topik_key_unique IF NOT EXISTS FOR (tp:Topik) REQUIRE tp.key IS UNIQUE",
        "CREATE CONSTRAINT konsep_key_unique IF NOT EXISTS FOR (k:Konsep) REQUIRE k.key IS UNIQUE",
    ]
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        for q in constraints:
            session.run(q)


def reset_database() -> int:
    """Hapus seluruh node dan relasi di Neo4j (digunakan saat --reset-neo4j)."""
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        cnt = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        session.run("MATCH (n) DETACH DELETE n")
    ensure_schema()
    return int(cnt)


def verse_exists_in_neo4j(ref: str) -> bool:
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        rec = session.run(
            "MATCH (t:Tafsir {ref: $ref})-[r]->() RETURN count(r) AS c",
            ref=ref,
        ).single()
        return bool(rec and rec["c"] > 0)


def get_existing_graph_context(max_concepts: int = 200) -> dict[str, Any]:
    """
    READ-BEFORE-WRITE:
    Membaca seluruh node (:Topik), (:Konsep), dan tipe relasi yang SUDAH ADA di Neo4j
    sebelum LLM mengekstrak ayat baru agar LLM dapat mencantolkan (reuse) node eksisting.
    """
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        topics = [
            {"label": r["label"], "key": r["key"], "verse_count": r["vc"]}
            for r in session.run(
                """
                MATCH (tp:Topik)
                OPTIONAL MATCH (t:Tafsir)-[:MEMBAHAS_TOPIK]->(tp)
                RETURN tp.label AS label, tp.key AS key, count(DISTINCT t) AS vc
                ORDER BY vc DESC, tp.label ASC
                """
            )
        ]

        concepts = [
            {
                "label": r["label"],
                "key": r["key"],
                "degree": r["deg"],
                "verse_refs": r["vrefs"] or [],
            }
            for r in session.run(
                """
                MATCH (k:Konsep)
                RETURN k.label AS label,
                       k.key AS key,
                       size(coalesce(k.verse_refs, [])) AS deg,
                       coalesce(k.verse_refs, []) AS vrefs
                ORDER BY deg DESC, k.label ASC
                LIMIT $limit
                """,
                limit=max_concepts,
            )
        ]

        rel_types = [
            r["relType"]
            for r in session.run(
                """
                MATCH ()-[r]->()
                RETURN DISTINCT type(r) AS relType
                ORDER BY relType ASC
                """
            )
        ]

    return {
        "topics": topics,
        "concepts": concepts,
        "relation_types": rel_types,
    }


def _detach_verse_contributions(session, ref: str) -> None:
    """
    Saat menimpa ulang (re-extract) satu ayat tertentu, hapus jejak `ref` dari relasi
    dan node bersama tanpa mengganggu ayat lain; hapus relasi/node jika menjadi yatim.
    """
    # 1. Hapus `ref` dari array verse_refs pada semua relasi
    session.run(
        """
        MATCH ()-[r]->()
        WHERE $ref IN coalesce(r.verse_refs, [])
        SET r.verse_refs = [x IN r.verse_refs WHERE x <> $ref]
        WITH r
        WHERE size(r.verse_refs) = 0
        DELETE r
        """,
        ref=ref,
    )
    # 2. Hapus relasi langsung yang mungkin tidak punya properti verse_refs dari Tafsir ini
    session.run(
        "MATCH (t:Tafsir {ref: $ref})-[r]-() DELETE r",
        ref=ref,
    )
    # 3. Hapus `ref` dari properti verse_refs, main_for_refs, dan verse_descriptions pada Konsep; hapus yang sudah tidak terhubung
    session.run(
        """
        MATCH (k:Konsep)
        WHERE $ref IN coalesce(k.verse_refs, []) OR $ref IN coalesce(k.main_for_refs, [])
        SET k.verse_refs = [x IN coalesce(k.verse_refs, []) WHERE x <> $ref],
            k.main_for_refs = [x IN coalesce(k.main_for_refs, []) WHERE x <> $ref],
            k.verse_descriptions = [d IN coalesce(k.verse_descriptions, []) WHERE NOT d STARTS WITH $desc_prefix]
        WITH k
        WHERE NOT (k)--()
        DELETE k
        """,
        ref=ref,
        desc_prefix=f"[{ref}]",
    )
    session.run(
        """
        MATCH (tp:Topik)
        WHERE NOT (tp)--()
        DELETE tp
        """,
    )


def upsert_verse_graph(item: dict[str, Any], extracted: ExtractedKnowledge) -> dict[str, Any]:
    """
    Simpan satu tafsir ayat & graf hasil ekstraksi ke dalam SATU Knowledge Graph Neo4j
    menggunakan kueri Cypher MERGE, sekaligus mengembalikan metrik Entity Linking.
    """
    ensure_schema()
    driver = get_driver()

    surah_number = int(item["surah_number"])
    ayah_number = int(item["ayah_number"])
    ayah_end = int(item["ayah_end"]) if item.get("ayah_end") else None
    surah_name = str(item.get("surah_name") or f"Surah {surah_number}")
    ref = make_verse_ref(surah_number, ayah_number, ayah_end)
    tafsir_label = (
        f"Tafsir QS. {surah_name}: {ayah_number}-{ayah_end}"
        if ayah_end and ayah_end > ayah_number
        else f"Tafsir QS. {surah_name}: {ayah_number}"
    )

    cypher_log: list[str] = []

    with driver.session(database=settings.NEO4J_DATABASE) as session:
        # Jika ayat sudah pernah masuk sebelumnya, bersihkan kontribusi lama ayat ini dulu
        _detach_verse_contributions(session, ref)

        # Snapshot eksisting SETELAH detach ayat ini (agar akurat mengukur reuse antar-ayat!)
        existing_topic_keys = {
            r["k"]: r["lbl"]
            for r in session.run("MATCH (tp:Topik) RETURN tp.key AS k, tp.label AS lbl")
        }
        existing_concept_keys = {
            r["k"]: r["lbl"]
            for r in session.run("MATCH (k:Konsep) RETURN k.key AS k, k.label AS lbl")
        }

        # 1. MERGE node (:Tafsir)
        session.run(
            """
            MERGE (t:Tafsir {ref: $ref})
            SET t.label = $label,
                t.surah_number = $surah_number,
                t.ayah_number = $ayah_number,
                t.ayah_end = $ayah_end,
                t.surah_name = $surah_name,
                t.arab = $arab,
                t.transliteration = $transliteration,
                t.translation = $translation,
                t.tafsir_ringkas = $tafsir_ringkas,
                t.tafsir_tahlili = $tafsir_tahlili,
                t.reference_topic = $reference_topic,
                t.main_object = $main_object,
                t.deskripsi = $deskripsi
            """,
            ref=ref,
            label=tafsir_label,
            surah_number=surah_number,
            ayah_number=ayah_number,
            ayah_end=ayah_end,
            surah_name=surah_name,
            arab=item.get("arab", ""),
            transliteration=item.get("transliteration", ""),
            translation=item.get("translation", ""),
            tafsir_ringkas=item.get("tafsir_ringkas", ""),
            tafsir_tahlili=item.get("tafsir_tahlili", ""),
            reference_topic=item.get("topic", ""),
            main_object=extracted.main_object or "",
            deskripsi=(item.get("translation") or "")[:400],
        )
        cypher_log.append(f"MERGE (:Tafsir {{ref: '{ref}', label: '{tafsir_label}'}})")

        # Petakan label node LLM -> (neo4j_label, unique_key, canonical_label)
        node_lookup: dict[str, tuple[str, str, str]] = {}
        node_lookup[norm_key(tafsir_label)] = ("Tafsir", ref, tafsir_label)

        linked_existing_topics: list[str] = []
        new_topics_created: list[str] = []
        linked_existing_concepts: list[str] = []
        new_concepts_created: list[str] = []

        # 2. MERGE semua node (:Topik) dan (:Konsep)
        for n in extracted.nodes:
            ntype = (n.type or "Konsep").strip()
            ntype_low = ntype.lower()
            lbl = (n.label or "").strip()
            if not lbl:
                continue
            key = norm_key(lbl)
            if not key:
                continue

            if ntype_low in ("tafsir", "ayat") or lbl.lower().startswith("tafsir qs"):
                node_lookup[key] = ("Tafsir", ref, tafsir_label)
                continue

            if "topik" in ntype_low:
                if key in existing_topic_keys:
                    canonical = existing_topic_keys[key]
                    if canonical not in linked_existing_topics:
                        linked_existing_topics.append(canonical)
                else:
                    canonical = lbl
                    existing_topic_keys[key] = canonical
                    if canonical not in new_topics_created:
                        new_topics_created.append(canonical)

                session.run(
                    """
                    MERGE (tp:Topik {key: $key})
                    ON CREATE SET tp.label = $label,
                                  tp.deskripsi = $deskripsi,
                                  tp.verse_refs = [$ref]
                    ON MATCH SET  tp.deskripsi = CASE WHEN coalesce(tp.deskripsi, '') = '' THEN $deskripsi ELSE tp.deskripsi END,
                                  tp.verse_refs = CASE WHEN $ref IN coalesce(tp.verse_refs, []) THEN tp.verse_refs ELSE coalesce(tp.verse_refs, []) + $ref END
                    """,
                    key=key,
                    label=canonical,
                    deskripsi=n.deskripsi or f"Topik pembahasan: {canonical}",
                    ref=ref,
                )
                node_lookup[key] = ("Topik", key, canonical)
                cypher_log.append(f"MERGE (:Topik {{key: '{key}', label: '{canonical}'}})")
            else:
                is_main = ntype_low == "objek utama"
                if key in existing_concept_keys:
                    canonical = existing_concept_keys[key]
                    if canonical not in linked_existing_concepts:
                        linked_existing_concepts.append(canonical)
                else:
                    canonical = lbl
                    existing_concept_keys[key] = canonical
                    if canonical not in new_concepts_created:
                        new_concepts_created.append(canonical)

                session.run(
                    """
                    MERGE (k:Konsep {key: $key})
                    ON CREATE SET k.label = $label,
                                  k.deskripsi = $deskripsi,
                                  k.verse_refs = [$ref],
                                  k.main_for_refs = CASE WHEN $is_main THEN [$ref] ELSE [] END,
                                  k.verse_descriptions = [$vdesc]
                    ON MATCH SET  k.deskripsi = CASE WHEN size(coalesce(k.deskripsi, '')) < size($deskripsi) THEN $deskripsi ELSE k.deskripsi END,
                                  k.verse_refs = CASE WHEN $ref IN coalesce(k.verse_refs, []) THEN k.verse_refs ELSE coalesce(k.verse_refs, []) + $ref END,
                                  k.main_for_refs = CASE
                                      WHEN $is_main AND NOT ($ref IN coalesce(k.main_for_refs, []))
                                      THEN coalesce(k.main_for_refs, []) + $ref
                                      ELSE coalesce(k.main_for_refs, [])
                                  END,
                                  k.verse_descriptions = coalesce(k.verse_descriptions, []) + $vdesc
                    """,
                    key=key,
                    label=canonical,
                    deskripsi=n.deskripsi or "",
                    ref=ref,
                    is_main=is_main,
                    vdesc=f"[{ref}] {n.deskripsi or ''}".strip(),
                )
                node_lookup[key] = ("Konsep", key, canonical)
                cypher_log.append(f"MERGE (:Konsep {{key: '{key}', label: '{canonical}'}})")

        # Pastikan topik utama tetap ada walau tidak muncul di array nodes
        for tname in extracted.topics or ([extracted.topic] if extracted.topic else []):
            tk = norm_key(tname)
            if tk and tk not in node_lookup:
                if tk in existing_topic_keys:
                    canonical = existing_topic_keys[tk]
                    if canonical not in linked_existing_topics:
                        linked_existing_topics.append(canonical)
                else:
                    canonical = tname.strip()
                    existing_topic_keys[tk] = canonical
                    if canonical not in new_topics_created:
                        new_topics_created.append(canonical)
                session.run(
                    """
                    MERGE (tp:Topik {key: $key})
                    ON CREATE SET tp.label = $label, tp.deskripsi = $desc, tp.verse_refs = [$ref]
                    ON MATCH SET tp.verse_refs = CASE WHEN $ref IN coalesce(tp.verse_refs, []) THEN tp.verse_refs ELSE coalesce(tp.verse_refs, []) + $ref END
                    """,
                    key=tk,
                    label=canonical,
                    desc=f"Topik pembahasan: {canonical}",
                    ref=ref,
                )
                node_lookup[tk] = ("Topik", tk, canonical)

        # 3. MERGE semua relasi dinamis dengan properti verse_refs
        saved_edges = 0
        relations_used: list[str] = []
        seen_edges: set[tuple[str, str, str]] = set()

        def resolve_node(raw_label: str) -> tuple[str, str, str] | None:
            k = norm_key(raw_label)
            if k in node_lookup:
                return node_lookup[k]
            if k.startswith("tafsir qs") or k.startswith("qs "):
                return ("Tafsir", ref, tafsir_label)
            return None

        for e in extracted.edges:
            src = resolve_node(e.source_node)
            tgt = resolve_node(e.target_node)
            if not src or not tgt:
                continue
            if src[0] == tgt[0] and src[1] == tgt[1]:
                continue  # hindari self-loop

            rel_type = sanitize_relation(e.relation)
            edge_sig = (f"{src[0]}:{src[1]}", rel_type, f"{tgt[0]}:{tgt[1]}")
            if edge_sig in seen_edges:
                continue
            seen_edges.add(edge_sig)

            src_label, src_id_val, src_canon = src
            tgt_label, tgt_id_val, tgt_canon = tgt
            src_prop = "ref" if src_label == "Tafsir" else "key"
            tgt_prop = "ref" if tgt_label == "Tafsir" else "key"

            # Tipe relasi sudah disanitasi ketat (A-Z0-9_ saja) sehingga aman diinterpolasi ke Cypher
            query = f"""
            MATCH (a:{src_label} {{{src_prop}: $src_val}})
            MATCH (b:{tgt_label} {{{tgt_prop}: $tgt_val}})
            MERGE (a)-[r:`{rel_type}`]->(b)
            ON CREATE SET r.verse_refs = [$ref]
            ON MATCH SET  r.verse_refs = CASE WHEN $ref IN coalesce(r.verse_refs, []) THEN r.verse_refs ELSE coalesce(r.verse_refs, []) + $ref END
            """
            session.run(query, src_val=src_id_val, tgt_val=tgt_id_val, ref=ref)
            saved_edges += 1
            relations_used.append(rel_type)
            cypher_log.append(f"MERGE ({src_canon})-[:{rel_type}]->({tgt_canon})")

        # Pastikan setiap Topik terhubung ke node Tafsir ini
        for tk, (nlab, nkey, ncanon) in list(node_lookup.items()):
            if nlab == "Topik":
                sig = (f"Tafsir:{ref}", "MEMBAHAS_TOPIK", f"Topik:{nkey}")
                if sig not in seen_edges:
                    session.run(
                        """
                        MATCH (t:Tafsir {ref: $ref})
                        MATCH (tp:Topik {key: $tk})
                        MERGE (t)-[r:MEMBAHAS_TOPIK]->(tp)
                        ON CREATE SET r.verse_refs = [$ref]
                        ON MATCH SET r.verse_refs = CASE WHEN $ref IN coalesce(r.verse_refs, []) THEN r.verse_refs ELSE coalesce(r.verse_refs, []) + $ref END
                        """,
                        ref=ref,
                        tk=nkey,
                    )
                    seen_edges.add(sig)
                    saved_edges += 1
                    relations_used.append("MEMBAHAS_TOPIK")

        linked_to_existing = bool(linked_existing_topics or linked_existing_concepts)

        # Simpan ringkasan metrik linking pada node Tafsir untuk kemudahan audit/evaluasi
        session.run(
            """
            MATCH (t:Tafsir {ref: $ref})
            SET t.linked_existing_topics = $lt,
                t.new_topics_created = $nt,
                t.linked_existing_concepts = $lc,
                t.new_concepts_created = $nc,
                t.linked_to_existing_graph = $linked
            """,
            ref=ref,
            lt=linked_existing_topics,
            nt=new_topics_created,
            lc=linked_existing_concepts,
            nc=new_concepts_created,
            linked=linked_to_existing,
        )

    return {
        "ref": ref,
        "tafsir_label": tafsir_label,
        "nodes_count": len(node_lookup),
        "edges_saved": saved_edges,
        "linked_existing_topics": linked_existing_topics,
        "new_topics_created": new_topics_created,
        "linked_existing_concepts": linked_existing_concepts,
        "new_concepts_created": new_concepts_created,
        "linked_to_existing_graph": linked_to_existing,
        "relations_used": sorted(set(relations_used)),
        "cypher_log": cypher_log,
    }


# ==============================================================================
# QUERY API FUNCTIONS UNTUK FASTAPI & FRONTEND
# ==============================================================================

def list_topics() -> list[dict[str, Any]]:
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        rows = session.run(
            """
            MATCH (tp:Topik)
            OPTIONAL MATCH (t:Tafsir)-[:MEMBAHAS_TOPIK]->(tp)
            RETURN tp.key AS id,
                   tp.label AS name,
                   coalesce(tp.deskripsi, '') AS description,
                   count(DISTINCT t) AS ayat_count
            ORDER BY ayat_count DESC, name ASC
            """
        )
        return [dict(r) for r in rows]


def _is_v2_schema(session) -> bool:
    rec = session.run("MATCH (a:Ayat) RETURN count(a) > 0 AS ok").single()
    return bool(rec and rec["ok"])


def list_ayat(topik: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        if _is_v2_schema(session):
            rows = session.run(
                """
                MATCH (a:Ayat)-[:MEMILIKI_TAFSIR]->(t:Tafsir)
                OPTIONAL MATCH (t)-[:MENGANDUNG_ENTITAS|MEMBAHAS_KONSEP]->(e)
                WITH a, t, collect(DISTINCT e.label)[0] AS main_obj, count(DISTINCT e) AS edge_count
                RETURN a.ref AS id,
                       a.ref AS ref,
                       toInteger(a.surah_number) AS surah_number,
                       toInteger(a.ayah_number) AS ayah_number,
                       null AS ayah_end,
                       a.surah_name AS surah_name,
                       'Tafsir QS. ' + a.surah_name + ': ' + a.ayah_number AS source,
                       coalesce(a.arab, '') AS arab,
                       coalesce(a.translation, '') AS translation,
                       coalesce(a.tafsir_ringkas, '') AS tafsir_ringkas,
                       coalesce(main_obj, '') AS main_object,
                       a.surah_name AS reference_topic,
                       [a.surah_name] AS topics,
                       edge_count > 0 AS linked_to_existing_graph,
                       edge_count
                ORDER BY toInteger(a.surah_number) ASC, toInteger(a.ayah_number) ASC
                """
            )
            data = []
            for r in rows:
                d = dict(r)
                d["topic"] = d["surah_name"]
                d["topics_list"] = [d["surah_name"]]
                d["topics"] = {"name": d["surah_name"], "description": ""}
                data.append(d)
        else:
            rows = session.run(
                """
                MATCH (t:Tafsir)
                OPTIONAL MATCH (t)-[:MEMBAHAS_TOPIK]->(tp:Topik)
                OPTIONAL MATCH (t)-[r]->()
                WITH t, collect(DISTINCT tp.label) AS topics, count(DISTINCT r) AS edge_count
                RETURN t.ref AS id,
                       t.ref AS ref,
                       t.surah_number AS surah_number,
                       t.ayah_number AS ayah_number,
                       t.ayah_end AS ayah_end,
                       t.surah_name AS surah_name,
                       t.label AS source,
                       t.arab AS arab,
                       t.translation AS translation,
                       t.tafsir_ringkas AS tafsir_ringkas,
                       t.main_object AS main_object,
                       t.reference_topic AS reference_topic,
                       topics,
                       coalesce(t.linked_to_existing_graph, false) AS linked_to_existing_graph,
                       edge_count
                ORDER BY t.surah_number ASC, t.ayah_number ASC
                """
            )
            data = []
            for r in rows:
                d = dict(r)
                primary_topic = d["topics"][0] if d["topics"] else (d.get("reference_topic") or "Umum")
                d["topic"] = primary_topic
                d["topics_list"] = d["topics"]
                d["topics"] = {"name": primary_topic, "description": ""}
                data.append(d)

    if topik and topik.lower() != "all":
        t_low = topik.strip().lower()
        data = [
            d for d in data
            if any(tp.lower() == t_low for tp in d.get("topics_list", []))
            or (d.get("topic") or "").lower() == t_low
        ]
    if q:
        kw = q.strip().lower()
        data = [
            d for d in data
            if kw in f"{d.get('surah_name')} {d.get('ref')} {d.get('translation')} {d.get('main_object')} {' '.join(d.get('topics_list', []))}".lower()
        ]
    return data


def _extract_verse_description(node_props: dict[str, Any], ref: str) -> str:
    """Ambil deskripsi spesifik ayat ini jika ada, fallback ke deskripsi umum node."""
    vdescs = node_props.get("verse_descriptions") or []
    prefix = f"[{ref}]"
    for vd in vdescs:
        if isinstance(vd, str) and vd.startswith(prefix):
            cleaned = vd[len(prefix):].strip()
            if cleaned:
                return cleaned
    return str(node_props.get("deskripsi") or "")


def get_ayat_detail(surah: int, ayat: int) -> dict[str, Any] | None:
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        if _is_v2_schema(session):
            rec = session.run(
                """
                MATCH (a:Ayat {ref: $ref})-[:MEMILIKI_TAFSIR]->(t:Tafsir)
                RETURN a, t LIMIT 1
                """,
                ref=f"{surah}:{ayat}",
            ).single()
            if not rec:
                return None
            a = dict(rec["a"])
            t = dict(rec["t"])
            uid = t["unit_id"]
            ref = a["ref"]

            nodes_map: dict[str, dict[str, Any]] = {}
            edges_list: list[dict[str, Any]] = []

            # 1. Node Ayat
            a_nid = f"Ayat:{ref}"
            nodes_map[a_nid] = {
                "id": a_nid,
                "label": f"QS. {a['surah_name']}: {a['ayah_number']}",
                "type": "Ayat",
                "deskripsi": a.get("translation", ""),
                "shared_verses": [ref],
                "ref": ref,
            }

            # 2. Node Tafsir
            t_nid = f"Tafsir:{uid}"
            nodes_map[t_nid] = {
                "id": t_nid,
                "label": f"Tafsir Tahlili {uid}",
                "type": "Tafsir",
                "deskripsi": (t.get("tafsir_tahlili") or "")[:300],
                "shared_verses": [ref],
                "ref": ref,
            }
            edges_list.append({
                "id": f"{a_nid}__MEMILIKI_TAFSIR__{t_nid}",
                "source_node_id": a_nid,
                "target_node_id": t_nid,
                "relation": ":MEMILIKI_TAFSIR",
            })

            rel_rows = session.run(
                """
                MATCH (t:Tafsir {unit_id: $uid})-[:DIDUKUNG_BUKTI]->(b:Bukti)
                MATCH (s)-[r {evidence_id: b.id}]->(o)
                WHERE (s:Entitas OR s:Konsep) AND (o:Entitas OR o:Konsep)
                RETURN labels(s)[0] AS s_lbl, properties(s) AS s_p,
                       type(r) AS rel,
                       r.agreement_status AS agree,
                       labels(o)[0] AS o_lbl, properties(o) AS o_p,
                       b.id AS b_id, b.quote AS bukti
                ORDER BY CASE WHEN r.agreement_status = 'agreed' THEN 0 ELSE 1 END
                LIMIT 6
                """,
                uid=uid,
            )
            seen_e: set[str] = set()
            for rr in rel_rows:
                sp = rr["s_p"]
                s_nid = f"{rr['s_lbl']}:{sp['key']}"
                if s_nid not in nodes_map:
                    nodes_map[s_nid] = {
                        "id": s_nid,
                        "label": sp.get("label", sp["key"]),
                        "type": "Entitas" if rr["s_lbl"] == "Entitas" else "Konsep",
                        "deskripsi": f"Status validasi: {rr['agree'] or 'verified'}",
                        "shared_verses": [x for x in str(sp.get("verse_refs", "")).split(";") if x],
                    }
                rel_t = "MENGANDUNG_ENTITAS" if rr["s_lbl"] == "Entitas" else "MEMBAHAS_KONSEP"
                eid1 = f"{t_nid}__{rel_t}__{s_nid}"
                if eid1 not in seen_e:
                    seen_e.add(eid1)
                    edges_list.append({"id": eid1, "source_node_id": t_nid, "target_node_id": s_nid, "relation": f":{rel_t}"})

                if rr["rel"] and rr["o_p"]:
                    op = rr["o_p"]
                    o_nid = f"{rr['o_lbl']}:{op['key']}"
                    if o_nid not in nodes_map:
                        nodes_map[o_nid] = {
                            "id": o_nid,
                            "label": op.get("label", op["key"]),
                            "type": "Konsep" if rr["o_lbl"] == "Konsep" else "Entitas",
                            "deskripsi": rr["bukti"] or "",
                            "shared_verses": [x for x in str(op.get("verse_refs", "")).split(";") if x],
                        }
                    eid2 = f"{s_nid}__{rr['rel']}__{o_nid}"
                    if eid2 not in seen_e:
                        seen_e.add(eid2)
                        edges_list.append({"id": eid2, "source_node_id": s_nid, "target_node_id": o_nid, "relation": f":{rr['rel']}"})

                if rr["b_id"] and rr["bukti"]:
                    b_nid = f"Bukti:{rr['b_id']}"
                    quote_full = str(rr["bukti"]).strip()
                    quote_short = (quote_full[:62] + "…") if len(quote_full) > 65 else quote_full
                    if b_nid not in nodes_map:
                        nodes_map[b_nid] = {
                            "id": b_nid,
                            "label": f"\"{quote_short}\"",
                            "type": "Bukti",
                            "deskripsi": quote_full,
                            "shared_verses": [ref],
                        }
                    eid3 = f"{t_nid}__DIDUKUNG_BUKTI__{b_nid}"
                    if eid3 not in seen_e:
                        seen_e.add(eid3)
                        edges_list.append({"id": eid3, "source_node_id": t_nid, "target_node_id": b_nid, "relation": ":DIDUKUNG_BUKTI"})
                    eid4 = f"{a_nid}__MEMILIKI_BUKTI__{b_nid}"
                    if eid4 not in seen_e:
                        seen_e.add(eid4)
                        edges_list.append({"id": eid4, "source_node_id": a_nid, "target_node_id": b_nid, "relation": ":MEMILIKI_BUKTI"})

            return {
                "id": ref,
                "ref": ref,
                "surah_number": int(a["surah_number"]),
                "ayah_number": int(a["ayah_number"]),
                "ayah_end": None,
                "surah_name": a["surah_name"],
                "source": t.get("source", "Tafsir Tahlili Kemenag RI"),
                "arab": a.get("arab", ""),
                "transliteration": a.get("transliteration", ""),
                "translation": a.get("translation", ""),
                "tafsir_ringkas": a.get("tafsir_ringkas", ""),
                "tafsir_tahlili": t.get("tafsir_tahlili", ""),
                "topic": a["surah_name"],
                "topics_list": [a["surah_name"]],
                "topics": {"name": a["surah_name"], "description": ""},
                "main_object": "",
                "graph": {
                    "nodes": list(nodes_map.values()),
                    "edges": edges_list,
                },
                "related_verses": [],
                "thematic_paths": [],
            }

        rec = session.run(
            """
            MATCH (t:Tafsir)
            WHERE t.surah_number = $surah
              AND (t.ayah_number = $ayat OR (t.ayah_end IS NOT NULL AND $ayat >= t.ayah_number AND $ayat <= t.ayah_end))
            OPTIONAL MATCH (t)-[:MEMBAHAS_TOPIK]->(tp:Topik)
            RETURN t, collect(DISTINCT {name: tp.label, description: coalesce(tp.deskripsi, '')}) AS topics
            LIMIT 1
            """,
            surah=surah,
            ayat=ayat,
        ).single()
        if not rec:
            return None

        t = dict(rec["t"])
        ref = t["ref"]
        topics = [tp for tp in rec["topics"] if tp.get("name")]

        # Ambil seluruh edges milik ayat ini beserta node ujungnya
        edge_recs = session.run(
            """
            MATCH (a)-[r]->(b)
            WHERE $ref IN coalesce(r.verse_refs, [])
            RETURN labels(a)[0] AS a_lbl, properties(a) AS a_props,
                   type(r) AS rel,
                   labels(b)[0] AS b_lbl, properties(b) AS b_props
            """,
            ref=ref,
        )

        nodes_map: dict[str, dict[str, Any]] = {}
        edges_list: list[dict[str, Any]] = []

        def register_node(n_lbl: str, props: dict[str, Any]) -> str:
            if n_lbl == "Tafsir":
                nid = f"Tafsir:{props['ref']}"
                if nid not in nodes_map:
                    nodes_map[nid] = {
                        "id": nid,
                        "label": props.get("label", f"Tafsir QS. {props['ref']}"),
                        "type": "Tafsir",
                        "deskripsi": props.get("translation") or props.get("deskripsi") or "",
                        "shared_verses": [props["ref"]],
                        "ref": props["ref"],
                    }
                return nid
            elif n_lbl == "Topik":
                nid = f"Topik:{props['key']}"
                if nid not in nodes_map:
                    nodes_map[nid] = {
                        "id": nid,
                        "label": props.get("label", props["key"]),
                        "type": "Topik",
                        "deskripsi": props.get("deskripsi") or f"Topik: {props.get('label')}",
                        "shared_verses": list(props.get("verse_refs") or []),
                    }
                return nid
            else:
                nid = f"Konsep:{props['key']}"
                if nid not in nodes_map:
                    is_main = ref in (props.get("main_for_refs") or [])
                    nodes_map[nid] = {
                        "id": nid,
                        "label": props.get("label", props["key"]),
                        "type": "Objek Utama" if is_main else "Konsep",
                        "deskripsi": _extract_verse_description(props, ref),
                        "shared_verses": list(props.get("verse_refs") or []),
                    }
                return nid

        # Pastikan node Tafsir selalu masuk
        register_node("Tafsir", t)

        for er in edge_recs:
            s_id = register_node(er["a_lbl"], er["a_props"])
            t_id = register_node(er["b_lbl"], er["b_props"])
            edges_list.append({
                "id": f"{s_id}__{er['rel']}__{t_id}",
                "source_node_id": s_id,
                "target_node_id": t_id,
                "relation": f":{er['rel']}",
            })

        # Hitung afiliasi topik tiap node Konsep dari graf Neo4j agar ayat multi-topik
        # dapat dikelompokkan secara hierarkis (Tafsir -> Topik -> Konsep) di visualisasi
        verse_topic_names = [tp["name"] for tp in topics if tp.get("name")]
        concept_keys = [
            nid.split(":", 1)[1]
            for nid, nd in nodes_map.items()
            if nid.startswith("Konsep:")
        ]
        if len(verse_topic_names) >= 2 and concept_keys:
            aff_recs = session.run(
                """
                MATCH (k:Konsep)
                WHERE k.key IN $keys
                OPTIONAL MATCH (vt:Tafsir)-[:MEMBAHAS_TOPIK]->(tp:Topik)
                WHERE vt.ref IN coalesce(k.verse_refs, [])
                  AND tp.label IN $vtopics
                RETURN k.key AS k, tp.label AS topic, count(DISTINCT vt) AS cnt
                """,
                keys=concept_keys,
                vtopics=verse_topic_names,
            )
            scores: dict[str, dict[str, int]] = {}
            for ar in aff_recs:
                if ar["topic"]:
                    scores.setdefault(ar["k"], {})[ar["topic"]] = int(ar["cnt"])

            # Fallback kata kunci ringan hanya saat skor co-occurrence di Neo4j seri (tie-breaker)
            topic_hints = {
                "astronomi": ("langit", "bintang", "matahari", "bulan", "orbit", "siang", "malam", "galaksi", "edar", "semesta"),
                "hidrologi": ("hujan", "air", "sungai", "tanah", "siklus", "mata air", "sumur"),
                "meteorologi": ("angin", "awan", "hujan", "kilat", "petir", "atmosfer", "cuaca", "guruh"),
                "geologi": ("bumi", "gunung", "gempa", "lempeng", "besi", "pasak", "guncangan"),
                "oseanografi": ("laut", "arus", "gelombang", "garam", "thermohalin", "barzakh"),
                "biologi": ("hewan", "lebah", "makhluk", "manusia", "hidup", "susu"),
                "botani": ("tumbuhan", "buah", "tanaman", "fotosintesis", "biji", "subur"),
                "akidah": ("allah", "kafir", "kekafiran", "kiamat", "siksa", "ibadah", "tauhid", "kebenaran"),
                "akhlak": ("manusia", "sombong", "syukur", "akhlak", "kebaikan"),
            }
            for ck in concept_keys:
                nid = f"Konsep:{ck}"
                node_obj = nodes_map.get(nid)
                if not node_obj:
                    continue
                lbl_low = (node_obj.get("label") or "").lower()
                c_scores = scores.get(ck, {})
                best_tp = verse_topic_names[0]
                best_val = -1.0
                for tp_name in verse_topic_names:
                    base = float(c_scores.get(tp_name, 0))
                    kws = topic_hints.get(tp_name.lower(), ())
                    bonus = 2.5 if any(kw in lbl_low for kw in kws) else 0.0
                    val = base + bonus
                    if val > best_val:
                        best_val = val
                        best_tp = tp_name
                node_obj["topic_group"] = best_tp
        elif len(verse_topic_names) == 1:
            for ck in concept_keys:
                nid = f"Konsep:{ck}"
                if nid in nodes_map:
                    nodes_map[nid]["topic_group"] = verse_topic_names[0]

        # Cari ayat-ayat lain yang terhubung lewat Topik atau Konsep bersama di Neo4j!
        related_recs = session.run(
            """
            MATCH (t:Tafsir {ref: $ref})
            MATCH (other:Tafsir)
            WHERE other.ref <> $ref
            OPTIONAL MATCH (t)-[:MEMBAHAS_TOPIK]->(tp:Topik)<-[:MEMBAHAS_TOPIK]-(other)
            WITH t, other, collect(DISTINCT tp.label) AS shared_topics
            OPTIONAL MATCH (k:Konsep)
            WHERE $ref IN coalesce(k.verse_refs, []) AND other.ref IN coalesce(k.verse_refs, [])
            WITH other, shared_topics, collect(DISTINCT k.label) AS shared_concepts
            WHERE size(shared_topics) > 0 OR size(shared_concepts) > 0
            RETURN other.ref AS ref,
                   other.surah_number AS surah_number,
                   other.ayah_number AS ayah_number,
                   other.ayah_end AS ayah_end,
                   other.surah_name AS surah_name,
                   other.main_object AS main_object,
                   shared_topics,
                   shared_concepts
            ORDER BY size(shared_concepts) DESC, size(shared_topics) DESC, other.surah_number ASC, other.ayah_number ASC
            """,
            ref=ref,
        )
        related_verses = [dict(r) for r in related_recs]

        # Hitung thematic paths (untuk evaluasi Cascading Error & GraphRAG Khairul)
        paths = _compute_paths_from_graph(f"Tafsir:{ref}", list(nodes_map.values()), edges_list)

    primary_topic = topics[0] if topics else {"name": t.get("reference_topic") or "Umum", "description": ""}
    return {
        **t,
        "id": ref,
        "topics": primary_topic,
        "topics_list": topics,
        "graph": {
            "nodes": list(nodes_map.values()),
            "edges": edges_list,
        },
        "related_verses": related_verses,
        "thematic_paths": paths,
    }


def _compute_paths_from_graph(
    root_id: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    max_depth: int = 12,
) -> list[str]:
    """Bangun daftar thematic path dari root (:Tafsir) hingga leaf (menghindari cycle)."""
    node_lbl = {n["id"]: n["label"] for n in nodes}
    adj: dict[str, list[tuple[str, str]]] = {}
    for e in edges:
        if e["relation"] == ":MEMBAHAS_TOPIK":
            continue
        adj.setdefault(e["source_node_id"], []).append((e["relation"], e["target_node_id"]))

    paths: list[str] = []

    def dfs(curr: str, visited: set[str], parts: list[str], depth: int):
        nexts = [x for x in adj.get(curr, []) if x[1] not in visited]
        if not nexts or depth >= max_depth:
            if len(parts) > 1:
                paths.append(" ".join(parts))
            return
        for rel, nxt in nexts:
            visited.add(nxt)
            dfs(nxt, visited, parts + [f"-[{rel}]->", node_lbl.get(nxt, nxt)], depth + 1)
            visited.remove(nxt)

    dfs(root_id, {root_id}, [node_lbl.get(root_id, root_id)], 0)
    return paths


def get_global_graph(topik: str | None = None, include_concepts: bool = True) -> dict[str, Any]:
    """
    Mengembalikan SATU Knowledge Graph Terpadu dari Neo4j (Tafsir + Topik + Konsep bersama)
    untuk visualisasi Peta Global yang saling bercabang antar-ayat.
    """
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        if topik and topik.lower() != "all":
            t_refs = [
                r["ref"]
                for r in session.run(
                    """
                    MATCH (t:Tafsir)-[:MEMBAHAS_TOPIK]->(tp:Topik)
                    WHERE toLower(tp.label) = toLower($topik)
                    RETURN DISTINCT t.ref AS ref
                    """,
                    topik=topik.strip(),
                )
            ]
        else:
            t_refs = [
                r["ref"]
                for r in session.run("MATCH (t:Tafsir) RETURN t.ref AS ref ORDER BY t.surah_number, t.ayah_number")
            ]

        ref_set = set(t_refs)
        nodes_map: dict[str, dict[str, Any]] = {}
        edges_list: list[dict[str, Any]] = []

        # Ambil semua node Tafsir terpilih
        for r in session.run(
            "MATCH (t:Tafsir) WHERE t.ref IN $refs RETURN properties(t) AS p ORDER BY t.surah_number, t.ayah_number",
            refs=list(ref_set),
        ):
            p = r["p"]
            nid = f"Tafsir:{p['ref']}"
            nodes_map[nid] = {
                "id": nid,
                "label": p.get("label", f"QS. {p['ref']}"),
                "type": "Tafsir",
                "ref": p["ref"],
                "surah_number": p.get("surah_number"),
                "ayah_number": p.get("ayah_number"),
                "ayah_end": p.get("ayah_end"),
                "surah_name": p.get("surah_name"),
                "translation": p.get("translation", ""),
                "main_object": p.get("main_object", ""),
                "deskripsi": p.get("translation", ""),
                "shared_verses": [p["ref"]],
            }

        # Ambil semua edges di mana salah satu verse_refs termasuk dalam ref_set
        edge_recs = session.run(
            """
            MATCH (a)-[r]->(b)
            WHERE any(v IN coalesce(r.verse_refs, []) WHERE v IN $refs)
            RETURN labels(a)[0] AS a_lbl, properties(a) AS a_props,
                   type(r) AS rel, coalesce(r.verse_refs, []) AS vrefs,
                   labels(b)[0] AS b_lbl, properties(b) AS b_props
            """,
            refs=list(ref_set),
        )

        for er in edge_recs:
            a_lbl, b_lbl = er["a_lbl"], er["b_lbl"]
            if not include_concepts and (a_lbl == "Konsep" or b_lbl == "Konsep"):
                continue

            def reg(nl: str, props: dict[str, Any]) -> str:
                if nl == "Tafsir":
                    nid = f"Tafsir:{props['ref']}"
                    if nid not in nodes_map:
                        nodes_map[nid] = {
                            "id": nid,
                            "label": props.get("label", f"QS. {props['ref']}"),
                            "type": "Tafsir",
                            "ref": props["ref"],
                            "surah_number": props.get("surah_number"),
                            "ayah_number": props.get("ayah_number"),
                            "surah_name": props.get("surah_name"),
                            "translation": props.get("translation", ""),
                            "main_object": props.get("main_object", ""),
                            "deskripsi": props.get("translation", ""),
                            "shared_verses": [props["ref"]],
                        }
                    return nid
                elif nl == "Topik":
                    nid = f"Topik:{props['key']}"
                    if nid not in nodes_map:
                        nodes_map[nid] = {
                            "id": nid,
                            "label": props.get("label", props["key"]),
                            "type": "Topik",
                            "deskripsi": props.get("deskripsi", ""),
                            "shared_verses": list(props.get("verse_refs") or []),
                        }
                    return nid
                else:
                    nid = f"Konsep:{props['key']}"
                    if nid not in nodes_map:
                        is_main_any = len(props.get("main_for_refs") or []) > 0
                        nodes_map[nid] = {
                            "id": nid,
                            "label": props.get("label", props["key"]),
                            "type": "Objek Utama" if is_main_any else "Konsep",
                            "deskripsi": props.get("deskripsi", ""),
                            "shared_verses": list(props.get("verse_refs") or []),
                        }
                    return nid

            s_id = reg(a_lbl, er["a_props"])
            t_id = reg(b_lbl, er["b_props"])
            edges_list.append({
                "id": f"{s_id}__{er['rel']}__{t_id}",
                "source_node_id": s_id,
                "target_node_id": t_id,
                "relation": f":{er['rel']}",
                "verse_refs": [v for v in er["vrefs"] if v in ref_set],
            })

        # Statistik graf global
        all_nodes = list(nodes_map.values())
        shared_concepts = [n for n in all_nodes if n["type"] in ("Konsep", "Objek Utama") and len(n.get("shared_verses", [])) > 1]
        distinct_rels = sorted({e["relation"] for e in edges_list})

        return {
            "nodes": all_nodes,
            "edges": edges_list,
            "stats": {
                "total_verses": sum(1 for n in all_nodes if n["type"] == "Tafsir"),
                "total_topics": sum(1 for n in all_nodes if n["type"] == "Topik"),
                "total_concepts": sum(1 for n in all_nodes if n["type"] in ("Konsep", "Objek Utama")),
                "shared_concepts_count": len(shared_concepts),
                "total_edges": len(edges_list),
                "distinct_relations": distinct_rels,
            },
        }


def get_graph_summary() -> dict[str, Any]:
    """Ringkasan statistik menyeluruh dari Neo4j untuk dashboard & evaluasi."""
    driver = get_driver()
    with driver.session(database=settings.NEO4J_DATABASE) as session:
        rec = session.run(
            """
            OPTIONAL MATCH (t:Tafsir) WITH count(t) AS total_verses
            OPTIONAL MATCH (tp:Topik) WITH total_verses, count(tp) AS total_topics
            OPTIONAL MATCH (k:Konsep)
            WITH total_verses, total_topics, count(k) AS total_concepts,
                 sum(CASE WHEN size(coalesce(k.verse_refs, [])) > 1 THEN 1 ELSE 0 END) AS shared_concepts
            OPTIONAL MATCH ()-[r]->()
            RETURN total_verses, total_topics, total_concepts, shared_concepts,
                   count(r) AS total_edges,
                   collect(DISTINCT type(r)) AS relation_types
            """
        ).single()
        return dict(rec) if rec else {}
