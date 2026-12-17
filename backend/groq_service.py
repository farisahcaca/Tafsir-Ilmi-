# -*- coding: utf-8 -*-
"""
Groq LLM Service: Ekstraksi Knowledge Graph Umum (Domain-Agnostic)
dengan Mekanisme Read-Before-Write Berbasis Tafsir Tahlili Kemenag RI.
======================================================================
Prinsip Arsitektur (sesuai revisi pembimbing):
1. Input 100% dari Tafsir Tahlili asli Kemenag RI (tanpa ringkasan AI / tafsir_text).
2. Prompt umum (domain-agnostic): bekerja untuk seluruh jenis ayat Al-Qur'an
   (sains/kauniyah, syariah, fikih, warisan/faraidh, keluarga, akhlak, akidah,
   sejarah, hewan, dll.) tanpa mengunci kategori, tanpa membatasi jumlah node,
   tanpa mengunci 4 relasi, dan tanpa hardcode rule khusus ayat tertentu.
3. Read-Before-Write: menerima konteks node (:Topik), (:Konsep), dan tipe relasi
   yang sudah ada di Neo4j agar LLM mencantolkan (reuse) node eksisting ketika
   konsepnya sama/setara, sehingga semua ayat menyatu dalam SATU graf terpadu.
4. Relasi dinamis & struktur bercabang (multi-branch DAG) mengikuti alur asli
   Tafsir Tahlili, serta mendukung tafsir multi-ayat (ayah_end).
"""

import ast
import json
import re
import time
from typing import Any
from groq import Groq
from config import settings
from models import (
    ExtractedKnowledge,
    VerseIdentification,
    clean_concept_label,
    sanitize_relation_label,
)
from quran_service import get_verse_detail, find_surah_number_by_name, SURAH_NAMES

client = Groq(api_key=settings.GROQ_API_KEY)

MAX_TAHLILI_CHARS = 7000
MODELS_TO_TRY = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]


def _norm_key(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    cleaned = re.sub(r"[^\w\s\-']", "", cleaned)
    return cleaned.strip()


def _truncate_smart(text: str, max_chars: int = MAX_TAHLILI_CHARS) -> str:
    """Potong teks panjang di batas kalimat agar tidak memutus kalimat di tengah."""
    if not text or len(text) <= max_chars:
        return text or ""
    cut = text[:max_chars]
    last_dot = max(cut.rfind(". "), cut.rfind(".\n"))
    if last_dot > int(max_chars * 0.7):
        return cut[: last_dot + 1]
    return cut


def clean_and_parse_json(raw_text: str) -> dict:
    """Bersihkan output LLM dan parse menjadi dictionary secara tangguh."""
    text = raw_text.strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    text_no_fence = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()
    try:
        return json.loads(text_no_fence)
    except Exception:
        pass

    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        candidate = text[first_brace : last_brace + 1]
        try:
            return json.loads(candidate)
        except Exception:
            candidate_no_comments = re.sub(r"//.*?\n", "\n", candidate)
            candidate_no_trailing = re.sub(r",\s*([\}\]])", r"\1", candidate_no_comments)
            try:
                return json.loads(candidate_no_trailing)
            except Exception:
                pass

    try:
        if first_brace != -1 and last_brace != -1:
            val = ast.literal_eval(text[first_brace : last_brace + 1])
            if isinstance(val, dict):
                return val
    except Exception:
        pass

    return json.loads(text)


def _format_existing_graph_context(existing_graph: dict[str, Any] | None) -> str:
    """Susun ringkasan node & relasi yang SUDAH ADA di Neo4j untuk Read-Before-Write."""
    if not existing_graph:
        return (
            "KONTEKS GRAPH NEO4J EKSISTING (READ-BEFORE-WRITE):\n"
            "- Database Neo4j masih kosong (ini adalah ayat pertama). Bangun node Topik dan Konsep yang bersih, "
            "ringkas (1-4 kata), dan umum agar mudah dicantolkan oleh ayat-ayat berikutnya.\n"
        )

    topics = existing_graph.get("topics") or []
    concepts = existing_graph.get("concepts") or []
    rel_types = existing_graph.get("relation_types") or []

    if not topics and not concepts:
        return (
            "KONTEKS GRAPH NEO4J EKSISTING (READ-BEFORE-WRITE):\n"
            "- Database Neo4j masih kosong (belum ada node sebelumnya). Bangun node Topik dan Konsep yang bersih "
            "dan ringkas (1-4 kata) agar mudah dicantolkan oleh ayat-ayat berikutnya.\n"
        )

    topic_lines = ", ".join(f'"{t["label"]}"' for t in topics[:60]) if topics else "(belum ada)"
    concept_lines = ", ".join(f'"{c["label"]}"' for c in concepts[:160]) if concepts else "(belum ada)"
    rel_lines = ", ".join(f":{r}" for r in rel_types[:50]) if rel_types else "(belum ada)"

    return (
        "KONTEKS GRAPH NEO4J EKSISTING (WAJIB DIPERHATIKAN — MEKANISME READ-BEFORE-WRITE):\n"
        f"- Node (:Topik) yang SUDAH ADA di Neo4j ({len(topics)}): {topic_lines}\n"
        f"- Node (:Konsep) yang SUDAH ADA di Neo4j ({len(concepts)}): {concept_lines}\n"
        f"- Tipe Relasi yang SUDAH PERNAH DIPAKAI di Neo4j: {rel_lines}\n"
        "ATURAN ENTITY LINKING (SANGAT PENTING — SEIMBANG & AKURAT):\n"
        "1. Sebelum membuat node Topik atau Konsep baru, PERIKSA daftar eksisting di atas!\n"
        "2. UNTUK (:Konsep): Jika tafsir ini membahas entitas/fenomena/hukum yang MAKNA atau OBJEKNYA SAMA dengan salah satu (:Konsep) di atas "
        "(misal di Neo4j sudah ada \"Air Hujan\", \"Angin\", \"Matahari\", \"Dua Laut\", atau \"Ahli Waris\"), "
        "GUNAKAN PERSIS NAMA LABEL YANG SUDAH ADA TERSEBUT (ejaan sama persis!) agar ayat ini langsung MENYATU ke graf Neo4j tanpa duplikat.\n"
        "3. UNTUK (:Topik): HANYA pakai ulang (:Topik) yang sudah ada jika BIDANG ILMU / TEMA UTAMANYA BENAR-BENAR SAMA. "
        "JANGAN memaksakan ayat berlainan bidang masuk ke topik yang terlalu umum (misalnya jangan memasukkan ayat kelautan/Oseanografi atau perbintangan/Astronomi ke topik 'Ekosistem' atau 'Hidrologi'). "
        "Jika bidang ilmunya berbeda dari daftar Topik eksisting, WAJIB buat node (:Topik) BARU yang spesifik dan tepat!\n"
        "4. Cantumkan label-label eksisting yang benar-benar Anda pakai ulang di field \"existing_nodes_reused\".\n"
    )


def extract_knowledge_graph(
    tafsir_tahlili: str,
    verse_hint: dict[str, Any] | None = None,
    existing_graph: dict[str, Any] | None = None,
) -> ExtractedKnowledge:
    """
    Ekstrak Knowledge Graph langsung dari Tafsir Tahlili asli Kemenag RI secara umum
    (tanpa topic_hint lock, tanpa ringkasan AI, dengan Read-Before-Write Neo4j).
    """
    tahlili_clean = _truncate_smart((tafsir_tahlili or "").strip(), MAX_TAHLILI_CHARS)
    if not tahlili_clean:
        raise ValueError("Teks tafsir_tahlili tidak boleh kosong.")

    verse_block = ""
    if verse_hint:
        s_name = verse_hint.get("surah_name") or SURAH_NAMES.get(int(verse_hint.get("surah_number", 0)), "")
        s_num = verse_hint.get("surah_number")
        a_num = verse_hint.get("ayah_number")
        a_end = verse_hint.get("ayah_end")
        ayah_str = f"{a_num}-{a_end}" if a_end and int(a_end) > int(a_num) else str(a_num)
        verse_block = (
            "IDENTITAS AYAT (REFERENSI AL-QUR'AN):\n"
            f"- Ayat: QS. {s_name} ({s_num}): {ayah_str}\n"
        )
        if verse_hint.get("translation"):
            verse_block += f"- Terjemahan Kemenag RI: {verse_hint['translation']}\n"

    existing_block = _format_existing_graph_context(existing_graph)

    prompt = f"""
Anda adalah pakar Rekayasa Pengetahuan (Knowledge Graph) untuk Tafsir Al-Qur'an (Tafsir Tahlili Kemenag RI).
Tugas Anda adalah mengekstrak Knowledge Graph yang AKURAT, TERHUBUNG, BERAKAR 100% PADA TEKS TAFSIR, dan UMUM (berlaku untuk berbagai tema ayat Al-Qur'an: sains/alam, hukum syariah, warisan, keluarga, akhlak, akidah, sejarah, kisah, hewan, dan lainnya).

{verse_block}
{existing_block}

PEDOMAN EKSTRAKSI KNOWLEDGE GRAPH:
1. STRICT GROUNDING (ANTI-HALUSINASI):
   - Ekstrak HANYA topik, konsep, fakta, hukum, proses, atau entitas yang BENAR-BENAR dijelaskan dalam teks Tafsir Tahlili di bawah ini.
   - DILARANG mengarang informasi di luar teks tafsir. Fokus pada POKOK BAHASAN UTAMA ayat dalam tafsir (jangan memecah contoh insidental atau detail remeh menjadi terlalu banyak node).

2. TOPIK PEMBAHASAN (`topics` & node bertipe `"Topik"`):
   - Tentukan 1 (atau lebih hanya jika tafsir benar-benar membahas lintas disiplin secara setara) nama Topik yang SPESIFIK sesuai disiplin ilmu / pokok kajian tafsir (1-3 kata, Bahasa Indonesia baku).
   - Contoh nama topik yang spesifik: "Astronomi" (langit, bintang, matahari, bulan, tata surya, semesta), "Meteorologi" (angin, awan, petir, hujan/cuaca atmosfer), "Hidrologi" (siklus air, air tanah, mata air, sungai), "Geologi" (gunung, bumi, gempa, lempeng, mineral/besi), "Oseanografi" (laut, dua laut, arus/gelombang laut), "Biologi" (hewan, lebah, susu, penciptaan manusia), "Botani" (tumbuhan, buah, biji, fotosintesis), "Hukum Waris", "Hukum Keluarga", "Fikih Ibadah", "Akhlak", "Akidah", "Sejarah".
   - Hindari nama topik yang terlalu kabur/payung besar seperti "Ekosistem", "Alam", atau "Sains" apabila ada nama disiplin ilmu/tema yang lebih spesifik dan tepat.
   - Pakai ulang nama Topik eksisting di Neo4j HANYA jika disiplin/temanya benar-benar sama; jika berbeda, buat node Topik baru yang tepat.

3. KONSEP & OBJEK UTAMA (node bertipe `"Objek Utama"` dan `"Konsep"`):
   - KELENGKAPAN KONSEP UTAMA: Ekstrak SELURUH konsep/aspek pokok yang benar-benar dibahas di teks Tafsir Tahlili secara utuh dan proporsional. Untuk tafsir yang singkat cukup 3-5 konsep; untuk tafsir yang panjang dan membahas beberapa aspek/sub-bahasan sekaligus, ekstrak 5 hingga 8 konsep inti agar tidak terjadi under-extraction (jangan memangkas tafsir panjang menjadi hanya 2 konsep!).
   - Tandai tepat 1 konsep yang paling sentral sebagai `"type": "Objek Utama"`, sisanya `"type": "Konsep"`.
   - PENAMAAN LABEL KONSEP (SANGAT PENTING UNTUK ENTITY LINKING):
     * Gunakan istilah Bahasa Indonesia baku yang RINGKAS, JELAS, dan UMUM (1-4 kata), sehingga mudah terhubung dengan ayat lain yang membahas konsep serupa.
     * Contoh label yang baik: "Air Hujan", "Awan", "Angin", "Matahari", "Bulan", "Peredaran Orbit", "Lempeng Bumi", "Gunung", "Air Laut", "Batas Dua Laut", "Pertumbuhan Tanaman", "Ahli Waris", "Pembagian Warisan", "Lebah Madu", "Penciptaan Langit", "Big Bang".
     * Jangan pakai kalimat panjang atau kata sambung menggantung di akhir label.
   - ATRIBUT `deskripsi`: Tulis ringkasan penjelasan konsep (1-2 kalimat) yang bersumber langsung dari teks Tafsir Tahlili ini.

4. STRUKTUR GRAF BERCABANG & RELASI DINAMIS (`edges`):
   - Graf TIDAK HARUS garis lurus tunggal! Jika tafsir menjelaskan beberapa aspek, cabang sebab-akibat, jenis/bagian, atau dua alur paralel, BUAT STRUKTUR BERCABANG (multi-branch DAG) yang paling merepresentasikan alur makna tafsir.
   - Hubungkan node `Tafsir` ke setiap node `Topik` dengan relasi `:MEMBAHAS_TOPIK`.
   - Hubungkan node `Tafsir` ke konsep pembuka/utama dengan relasi yang sesuai (misalnya `:MENJELASKAN`, `:MENYEBUTKAN`, `:MENETAPKAN`, `:MEMERINTAHKAN`, dll.).
   - Untuk relasi antar-Konsep, PILIH kata kerja relasi semantik DINAMIS yang PALING AKURAT secara makna kalimat tafsir:
     * ARAH PANAH WAJIB BENAR SECARA LOGIKA: `source_node` adalah penyebab/pelaku aksi dan `target_node` adalah akibat/penerima aksi (JANGAN terbalik!).
     * Gunakan `:MENYEBABKAN` khusus ketika `source_node` benar-benar memicu terciptanya suatu proses, peristiwa, atau kondisi baru pada `target_node`.
     * Ketika suatu proses/entitas bekerja, menjaga, atau berdampak pada suatu objek/wadah/pihak yang sudah ada, pilih kata kerja aksi yang SPESIFIK sesuai isi tafsir — misalnya `:MENGAIRI`, `:MELINDUNGI`, `:MENJAGA`, `:MEMENGARUHI`, `:MENOPANG`, `:MENGATUR`, `:MEMILIKI_BAGIAN`, `:BERFUNGSI_SEBAGAI`, `:MENYEDIAKAN_TEMPAT`, `:MEWAJIBKAN`, `:MELARANG`, `:MENDAPAT_BAGIAN`, `:DIPISAHKAN_OLEH`, `:DIPENGARUHI_OLEH`, `:MENGGERAKKAN`, `:MENGHASILKAN`, `:BERLANJUT_KE`, `:BERASAL_DARI`, `:BERKAITAN_DENGAN` (JANGAN menyalin relasi yang tidak cocok dengan topik tafsir!).
   - Pastikan seluruh konsep terhubung dari node `Tafsir` (tidak ada node terisolasi/yatim) dan hindari siklus (loop) yang memutar balik.

TEKS TAFSIR TAHLILI ASLI KEMENAG RI:
\"\"\"
{tahlili_clean}
\"\"\"

Keluarkan HANYA JSON valid (tanpa markdown ```json, tanpa komentar di luar JSON) dengan skema berikut:
{{
  "verse_identification": {{
    "surah_name": "Nama Surah",
    "surah_number": 2,
    "ayah_number": 22,
    "ayah_end": null,
    "reason": "Alasan singkat identifikasi ayat"
  }},
  "topics": ["Nama Topik Utama"],
  "main_object": "Label Objek Utama (harus sama persis dengan salah satu label node)",
  "existing_nodes_reused": ["Daftar label node eksisting Neo4j yang dipakai ulang, kosong [] jika tidak ada"],
  "nodes": [
    {{"label": "Tafsir QS. [Surah]: [Ayat]", "type": "Tafsir", "deskripsi": "Ringkasan pokok ayat sesuai tafsir"}},
    {{"label": "Nama Topik Utama", "type": "Topik", "deskripsi": "Penjelasan singkat ruang lingkup topik"}},
    {{"label": "Konsep Inti 1", "type": "Objek Utama", "deskripsi": "Penjelasan konsep 1 langsung dari Tafsir Tahlili"}},
    {{"label": "Konsep 2", "type": "Konsep", "deskripsi": "Penjelasan konsep 2 langsung dari Tafsir Tahlili"}},
    {{"label": "Konsep 3", "type": "Konsep", "deskripsi": "Penjelasan konsep 3 langsung dari Tafsir Tahlili"}},
    {{"label": "Konsep 4", "type": "Konsep", "deskripsi": "Penjelasan konsep 4 langsung dari Tafsir Tahlili"}},
    {{"label": "Konsep 5", "type": "Konsep", "deskripsi": "Penjelasan konsep 5 langsung dari Tafsir Tahlili"}}
  ],
  "edges": [
    {{"source_node": "Tafsir QS. [Surah]: [Ayat]", "target_node": "Nama Topik Utama", "relation": ":MEMBAHAS_TOPIK"}},
    {{"source_node": "Tafsir QS. [Surah]: [Ayat]", "target_node": "Konsep Inti 1", "relation": ":MENJELASKAN"}},
    {{"source_node": "Tafsir QS. [Surah]: [Ayat]", "target_node": "Konsep 3", "relation": ":MENJELASKAN"}},
    {{"source_node": "Konsep Inti 1", "target_node": "Konsep 2", "relation": ":KATA_KERJA_RELASI_SESUAI_TAFSIR"}},
    {{"source_node": "Konsep Inti 1", "target_node": "Konsep 4", "relation": ":KATA_KERJA_RELASI_SESUAI_TAFSIR"}},
    {{"source_node": "Konsep 3", "target_node": "Konsep 5", "relation": ":KATA_KERJA_RELASI_SESUAI_TAFSIR"}}
  ]
}}
"""

    response = None
    last_error = None

    for model_name in MODELS_TO_TRY:
        model_max_tokens = 900 if "qwen" in model_name else 2400
        for attempt in range(3):
            try:
                response = client.chat.completions.create(
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are a general-purpose Quranic Tafsir Knowledge Graph extraction assistant. "
                                "Extract accurate, domain-agnostic knowledge graphs strictly grounded in the provided "
                                "Kemenag RI Tafsir Tahlili text (applicable to any Quranic subject: science, jurisprudence/syariah, "
                                "inheritance, family, ethics, theology, history, etc.). "
                                "Follow Read-Before-Write strictly: reuse exact existing Neo4j Topik and Konsep labels whenever "
                                "the meaning matches so all verses merge into one unified connected Knowledge Graph. "
                                "Extract ALL core concepts and sub-topics discussed in the tafsir (typically 5-8 concepts for detailed tafsir, 3-5 for short tafsir) "
                                "using concise Indonesian labels (1-4 words), natural branching DAG structures, and precise Indonesian :UPPER_SNAKE_CASE action-verb relations "
                                "(do NOT overuse :MENYEBABKAN for non-causal actions; use specific verbs like :MENYUBURKAN, :MELINDUNGI, :MENGATUR, :MEMILIKI_BAGIAN, :MENGHASILKAN, :MEWAJIBKAN, etc.). "
                                "Output ONLY valid raw JSON."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    model=model_name,
                    temperature=0.1,
                    max_tokens=model_max_tokens,
                    response_format={"type": "json_object"},
                )
                break
            except Exception as api_err:
                last_error = api_err
                err_str = str(api_err).lower()
                if any(k in err_str for k in ("rate", "429", "time", "503", "502", "connection")) and attempt < 2:
                    time.sleep(10.0 * (attempt + 1))
                    continue
                break
        if response:
            break

    if not response:
        raise RuntimeError(f"Gagal mendapatkan respons dari Groq LLM: {last_error}")

    raw_content = (response.choices[0].message.content or "").strip()
    data = clean_and_parse_json(raw_content)
    if not isinstance(data, dict):
        data = {}

    # 1. Identifikasi Ayat (mendukung single-ayat dan multi-ayat ayah_end)
    verse_id_raw = data.get("verse_identification")
    if not isinstance(verse_id_raw, dict):
        verse_id_raw = {}

    surah_name = verse_id_raw.get("surah_name")
    surah_number = verse_id_raw.get("surah_number")
    ayah_number = verse_id_raw.get("ayah_number")
    ayah_end = verse_id_raw.get("ayah_end")
    reason = verse_id_raw.get("reason") or ""

    if not surah_number and surah_name:
        surah_number = find_surah_number_by_name(str(surah_name))

    if not surah_number or not ayah_number:
        m = re.search(
            r"(?:Surah|QS\.?)\s+([A-Za-z\s'\-]+?)\s*(?:/\d+)?\s*(?:Ayat|:)?\s*(\d+)(?:\s*[-–]\s*(\d+))?",
            tahlili_clean,
            re.IGNORECASE,
        )
        if m:
            matched_num = find_surah_number_by_name(m.group(1).strip())
            if matched_num:
                surah_number = matched_num
                surah_name = SURAH_NAMES.get(matched_num, m.group(1).strip())
                ayah_number = int(m.group(2))
                if m.group(3):
                    ayah_end = int(m.group(3))

    verse_detail = None
    if verse_hint and verse_hint.get("surah_number") and verse_hint.get("ayah_number"):
        surah_number = int(verse_hint["surah_number"])
        ayah_number = int(verse_hint["ayah_number"])
        ayah_end = int(verse_hint["ayah_end"]) if verse_hint.get("ayah_end") else None
        surah_name = verse_hint.get("surah_name") or SURAH_NAMES.get(surah_number)
        reason = reason or "Identitas ayat berasal dari referensi Al-Qur'an input."
        verse_detail = {
            "surah_name": surah_name,
            "text": verse_hint.get("arab", ""),
            "transliteration": verse_hint.get("transliteration", ""),
            "translation": verse_hint.get("translation", ""),
        }
    elif surah_number and ayah_number:
        try:
            surah_number = int(surah_number)
            ayah_number = int(ayah_number)
            ayah_end = int(ayah_end) if ayah_end else None
            verse_detail = get_verse_detail(surah_number, ayah_number)
            if verse_detail:
                surah_name = verse_detail["surah_name"]
        except Exception:
            pass

    if surah_name and ayah_number:
        if ayah_end and int(ayah_end) > int(ayah_number):
            verse_label = f"Tafsir QS. {surah_name}: {ayah_number}-{ayah_end}"
        else:
            verse_label = f"Tafsir QS. {surah_name}: {ayah_number}"
    else:
        verse_label = "Tafsir Al-Qur'an"

    verse_info_obj = None
    if surah_number and ayah_number:
        verse_info_obj = VerseIdentification(
            surah_number=int(surah_number),
            surah_name=str(surah_name or f"Surah {surah_number}"),
            ayah_number=int(ayah_number),
            ayah_end=int(ayah_end) if ayah_end and int(ayah_end) > int(ayah_number) else None,
            reason=str(reason or "Teridentifikasi dari isi teks Tafsir Tahlili."),
            arabic=verse_detail.get("text") if verse_detail else None,
            latin=verse_detail.get("transliteration") if verse_detail else None,
            terjemahan=verse_detail.get("translation") if verse_detail else None,
            label=verse_label,
        )

    # 2. Kumpulkan & Standarisasi Nodes (TANPA RENAME_MAP / hardcode domain)
    raw_nodes_in = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    raw_edges_in = data.get("edges") if isinstance(data.get("edges"), list) else []

    raw_nodes: list[dict[str, Any]] = []
    for n in raw_nodes_in:
        if isinstance(n, dict):
            raw_nodes.append(dict(n))
        elif isinstance(n, str) and n.strip():
            raw_nodes.append({"label": n.strip(), "type": "Konsep", "deskripsi": ""})

    raw_edges: list[dict[str, Any]] = [dict(e) for e in raw_edges_in if isinstance(e, dict)]

    # Node Tafsir
    deskripsi_tafsir = (
        f"[{verse_label}] {verse_detail['translation']}"
        if verse_detail and verse_detail.get("translation")
        else tahlili_clean[:240]
    )
    tafsir_node = next(
        (n for n in raw_nodes if str(n.get("type", "")).lower() in {"tafsir", "ayat"}),
        None,
    )
    if tafsir_node:
        tafsir_node = {
            "label": verse_label,
            "type": "Tafsir",
            "deskripsi": str(tafsir_node.get("deskripsi") or deskripsi_tafsir),
        }
    else:
        tafsir_node = {"label": verse_label, "type": "Tafsir", "deskripsi": deskripsi_tafsir}

    # Daftar Topik (boleh >1 jika lintas tema, tanpa topic_hint lock!)
    raw_topics_field = data.get("topics")
    topics_list: list[str] = []
    if isinstance(raw_topics_field, list):
        for t in raw_topics_field:
            if isinstance(t, str) and t.strip():
                topics_list.append(clean_concept_label(t, max_words=3))
    elif isinstance(data.get("topic"), str) and data["topic"].strip():
        topics_list.append(clean_concept_label(data["topic"], max_words=3))

    # Map label mentah -> label final agar edge LLM tidak putus saat label dirapikan
    label_remap: dict[str, str] = {}
    topik_nodes_map: dict[str, dict[str, Any]] = {}
    concept_nodes_map: dict[str, dict[str, Any]] = {}

    for n in raw_nodes:
        raw_lbl = str(n.get("label", "")).strip()
        if not raw_lbl:
            continue
        ntype_low = str(n.get("type", "Konsep")).strip().lower()
        if ntype_low in {"tafsir", "ayat"} or raw_lbl.lower().startswith("tafsir qs"):
            label_remap[_norm_key(raw_lbl)] = verse_label
            continue

        cleaned_lbl = clean_concept_label(raw_lbl, max_words=4)
        if not cleaned_lbl:
            continue
        k_raw = _norm_key(raw_lbl)
        k_clean = _norm_key(cleaned_lbl)
        label_remap[k_raw] = cleaned_lbl
        label_remap[k_clean] = cleaned_lbl

        desc = str(n.get("deskripsi") or n.get("description") or "").strip()

        if "topik" in ntype_low or ntype_low == "kategori":
            if k_clean not in topik_nodes_map:
                topik_nodes_map[k_clean] = {
                    "label": cleaned_lbl,
                    "type": "Topik",
                    "deskripsi": desc or f"Topik pembahasan: {cleaned_lbl}",
                }
            if cleaned_lbl not in topics_list:
                topics_list.append(cleaned_lbl)
        else:
            is_main = ntype_low == "objek utama"
            if k_clean not in concept_nodes_map:
                concept_nodes_map[k_clean] = {
                    "label": cleaned_lbl,
                    "type": "Objek Utama" if is_main else "Konsep",
                    "deskripsi": desc,
                }
            else:
                if is_main:
                    concept_nodes_map[k_clean]["type"] = "Objek Utama"
                if len(desc) > len(concept_nodes_map[k_clean]["deskripsi"]):
                    concept_nodes_map[k_clean]["deskripsi"] = desc

    # Pastikan semua topik di `topics_list` juga ada sebagai node Topik
    if not topics_list:
        topics_list = ["Umum"]
    for tname in topics_list:
        tk = _norm_key(tname)
        if tk and tk not in topik_nodes_map:
            topik_nodes_map[tk] = {
                "label": tname,
                "type": "Topik",
                "deskripsi": f"Topik pembahasan: {tname}",
            }
            label_remap[tk] = tname

    primary_topic = topics_list[0]
    topik_nodes = list(topik_nodes_map.values())
    concept_nodes = list(concept_nodes_map.values())

    # Pastikan tepat 1 Objek Utama jika ada konsep
    main_object_raw = str(data.get("main_object") or "").strip()
    main_object = clean_concept_label(main_object_raw, max_words=4) if main_object_raw else ""
    explicit_mains = [c for c in concept_nodes if c["type"] == "Objek Utama"]

    if len(explicit_mains) == 1:
        main_object = explicit_mains[0]["label"]
    elif concept_nodes:
        for c in concept_nodes:
            c["type"] = "Konsep"
        matched_main = None
        if main_object:
            mk = _norm_key(main_object)
            for c in concept_nodes:
                ck = _norm_key(c["label"])
                if mk == ck or mk in ck or ck in mk:
                    matched_main = c
                    break
        if matched_main is None:
            matched_main = explicit_mains[0] if explicit_mains else concept_nodes[0]
        matched_main["type"] = "Objek Utama"
        main_object = matched_main["label"]

    final_nodes = [tafsir_node] + topik_nodes + concept_nodes
    valid_by_key = {_norm_key(n["label"]): n["label"] for n in final_nodes}
    valid_by_key[_norm_key(verse_label)] = verse_label

    # 3. Validasi Edges (PERTAHANKAN struktur bercabang & relasi dinamis dari LLM!)
    def resolve_lbl(raw: str) -> str | None:
        if not raw:
            return None
        k = _norm_key(raw)
        if k in valid_by_key:
            return valid_by_key[k]
        if k in label_remap:
            remapped = label_remap[k]
            rk = _norm_key(remapped)
            if rk in valid_by_key:
                return valid_by_key[rk]
        if k.startswith("tafsir qs") or k.startswith("qs "):
            return verse_label
        return None

    final_edges: list[dict[str, str]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_edge(src: str, tgt: str, rel: str):
        if src == tgt:
            return
        norm_rel = sanitize_relation_label(rel)
        sig = (src, norm_rel, tgt)
        if sig not in seen_edges:
            seen_edges.add(sig)
            final_edges.append({
                "source_node": src,
                "target_node": tgt,
                "relation": norm_rel,
            })

    # Selalu hubungkan Tafsir -> Topik
    for tp in topik_nodes:
        add_edge(verse_label, tp["label"], ":MEMBAHAS_TOPIK")

    # Pertahankan seluruh relasi dinamis & bercabang yang dihasilkan LLM
    for e in raw_edges:
        s = resolve_lbl(str(e.get("source_node", "")).strip())
        t = resolve_lbl(str(e.get("target_node", "")).strip())
        r = str(e.get("relation", "")).strip()
        if not s or not t or s == t:
            continue
        add_edge(s, t, r)

    # Cek keterjangkauan dari root Tafsir; hubungkan konsep yatim yang benar-benar terputus
    adj: dict[str, list[str]] = {}
    for e in final_edges:
        adj.setdefault(e["source_node"], []).append(e["target_node"])

    reachable = {verse_label}
    queue = [verse_label]
    while queue:
        curr = queue.pop(0)
        for nxt in adj.get(curr, []):
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)

    # Jika ada konsep yang belum terjangkau dari Tafsir, hubungkan node hulu-nya (in-degree 0) ke Tafsir
    incoming_count: dict[str, int] = {c["label"]: 0 for c in concept_nodes}
    for e in final_edges:
        if e["target_node"] in incoming_count:
            incoming_count[e["target_node"]] += 1

    for c in concept_nodes:
        lbl = c["label"]
        if lbl not in reachable and incoming_count.get(lbl, 0) == 0:
            add_edge(verse_label, lbl, ":MENJELASKAN")
            adj.setdefault(verse_label, []).append(lbl)
            # Re-BFS dari lbl
            q2 = [lbl]
            reachable.add(lbl)
            while q2:
                curr = q2.pop(0)
                for nxt in adj.get(curr, []):
                    if nxt not in reachable:
                        reachable.add(nxt)
                        q2.append(nxt)

    # Jika masih ada konsep yang berada dalam siklus terisolasi tanpa koneksi ke Tafsir
    for c in concept_nodes:
        lbl = c["label"]
        if lbl not in reachable:
            add_edge(verse_label, lbl, ":MENJELASKAN")
            reachable.add(lbl)

    reused_raw = data.get("existing_nodes_reused")
    existing_reused = [str(x).strip() for x in reused_raw if str(x).strip()] if isinstance(reused_raw, list) else []

    return ExtractedKnowledge(
        topic=primary_topic,
        topics=topics_list,
        main_object=main_object or (concept_nodes[0]["label"] if concept_nodes else None),
        verse_info=verse_info_obj,
        existing_nodes_reused=existing_reused,
        nodes=final_nodes,
        edges=final_edges,
    )
