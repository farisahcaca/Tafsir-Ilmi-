"""
DB Service: Operasi Supabase untuk data Ayat Kauniyah & Knowledge Graph.

Catatan revisi: sistem kini hanya menampilkan (read-only) data dari dataset
`quran_ayat_kauniyah.json`. Penulisan data hanya dilakukan oleh skrip admin
`import_dataset.py`, BUKAN oleh pengguna melalui antarmuka web.
"""
from config import supabase
from models import ExtractedKnowledge

TOPIC_DESCRIPTIONS = {
    "Meteorologi": "Ilmu yang mempelajari atmosfer: angin, awan, hujan, kilat, dan cuaca.",
    "Hidrologi": "Ilmu yang mempelajari siklus air, air hujan, air tanah, sungai, dan sumber air.",
    "Astronomi": "Ilmu yang mempelajari benda langit: matahari, bulan, bintang, orbit, dan alam semesta.",
    "Geologi": "Ilmu yang mempelajari bumi: gunung, lapisan bumi, batuan, dan pergerakan kerak bumi.",
    "Oseanografi": "Ilmu yang mempelajari lautan: arus, massa air laut, dan pertemuan dua lautan.",
}


def _require_db():
    if not supabase:
        raise Exception("Koneksi Supabase belum dikonfigurasi (cek backend/.env).")


def get_or_create_topic(name: str) -> str:
    _require_db()
    res = supabase.table("topics").select("id").eq("name", name).execute()
    if res.data:
        return res.data[0]["id"]
    new_topic = supabase.table("topics").insert({
        "name": name,
        "description": TOPIC_DESCRIPTIONS.get(name, f"Kategori sains utama: {name}"),
    }).execute()
    return new_topic.data[0]["id"]


def upsert_ayat(item: dict) -> str:
    """Simpan / perbarui satu ayat kauniyah ke tabel `tafsir`. Mengembalikan tafsir_id."""
    _require_db()
    topic_id = get_or_create_topic(item["topic"])
    payload = {
        "surah_number": item["surah_number"],
        "ayah_number": item["ayah_number"],
        "surah_name": item["surah_name"],
        "arab": item.get("arab", ""),
        "transliteration": item.get("transliteration", ""),
        "translation": item.get("translation", ""),
        "content": item.get("tafsir_text", ""),          # Tafsir Ilmi (penjelasan sains)
        "tafsir_ringkas": item.get("tafsir_ringkas", ""),
        "tafsir_tahlili": item.get("tafsir_tahlili", ""),
        "source": f"QS. {item['surah_name']}: {item['ayah_number']}",
        "topic_id": topic_id,
    }
    existing = (
        supabase.table("tafsir").select("id")
        .eq("surah_number", item["surah_number"])
        .eq("ayah_number", item["ayah_number"])
        .execute()
    )
    if existing.data:
        tafsir_id = existing.data[0]["id"]
        supabase.table("tafsir").update(payload).eq("id", tafsir_id).execute()
        return tafsir_id
    inserted = supabase.table("tafsir").insert(payload).execute()
    return inserted.data[0]["id"]


def count_graph_nodes(tafsir_id: str) -> int:
    _require_db()
    res = supabase.table("nodes").select("id").eq("tafsir_id", tafsir_id).execute()
    return len(res.data or [])


def replace_graph(tafsir_id: str, data: ExtractedKnowledge) -> dict:
    """Hapus graph lama milik ayat ini lalu simpan graph baru."""
    _require_db()
    supabase.table("edges").delete().eq("tafsir_id", tafsir_id).execute()
    supabase.table("nodes").delete().eq("tafsir_id", tafsir_id).execute()

    node_id_map = {}
    for node in data.nodes:
        inserted = supabase.table("nodes").insert({
            "tafsir_id": tafsir_id,
            "label": node.label,
            "type": node.type,
            "deskripsi": node.deskripsi or "",
        }).execute()
        node_id_map[node.label] = inserted.data[0]["id"]

    saved_edges = 0
    for edge in data.edges:
        s_id = node_id_map.get(edge.source_node)
        t_id = node_id_map.get(edge.target_node)
        if s_id and t_id:
            supabase.table("edges").insert({
                "tafsir_id": tafsir_id,
                "source_node_id": s_id,
                "target_node_id": t_id,
                "relation": edge.relation,
            }).execute()
            saved_edges += 1

    if data.main_object:
        supabase.table("tafsir").update({"main_object": data.main_object}).eq("id", tafsir_id).execute()

    return {"nodes_saved": len(node_id_map), "edges_saved": saved_edges}


def delete_non_dataset_rows() -> int:
    """Hapus data tafsir lama (hasil input user / versi lama) yang tidak berasal dari dataset."""
    _require_db()
    res = supabase.table("tafsir").select("id").is_("surah_number", "null").execute()
    ids = [r["id"] for r in (res.data or [])]
    for t_id in ids:
        supabase.table("edges").delete().eq("tafsir_id", t_id).execute()
        supabase.table("nodes").delete().eq("tafsir_id", t_id).execute()
        supabase.table("tafsir").delete().eq("id", t_id).execute()
    return len(ids)


def delete_unused_topics(keep: set[str]) -> int:
    """Hapus topik lama yang tidak dipakai dataset (misal hasil klasifikasi AI versi lama)."""
    _require_db()
    res = supabase.table("topics").select("id, name").execute()
    removed = 0
    for t in res.data or []:
        if t["name"] not in keep:
            used = supabase.table("tafsir").select("id").eq("topic_id", t["id"]).limit(1).execute()
            if not used.data:
                supabase.table("topics").delete().eq("id", t["id"]).execute()
                removed += 1
    return removed
