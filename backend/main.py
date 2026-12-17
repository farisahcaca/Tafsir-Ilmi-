# -*- coding: utf-8 -*-
"""
FastAPI Backend untuk Sistem Informasi Knowledge Graph Tafsir Al-Qur'an (Neo4j).
================================================================================
Seluruh endpoint membaca & menulis langsung ke SATU Knowledge Graph terpadu di
Neo4j lokal (menggantikan tabel nodes/edges Supabase), mendukung:
- Eksplorasi ayat kauniyah (100% Tafsir Ringkas & Tafsir Tahlili asli Kemenag RI)
- Visualisasi 1 Knowledge Graph global terpadu & subgraf per ayat bercabang
- Thematic Paths per ayat (untuk evaluasi Cascading Error & GraphRAG Khairul)
- Ekstraksi live umum (domain-agnostic) dengan mekanisme Read-Before-Write
"""

from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from neo4j_service import (
    get_ayat_detail,
    get_existing_graph_context,
    get_global_graph,
    get_graph_summary,
    list_ayat,
    list_topics,
    upsert_verse_graph,
)
from groq_service import extract_knowledge_graph
from quran_service import get_verse_detail, SURAH_NAMES

app = FastAPI(
    title="Knowledge Graph Tafsir Al-Qur'an API (Neo4j)",
    description=(
        "API berbasis Neo4j untuk eksplorasi dan konstruksi otomatis Knowledge Graph "
        "Tafsir Tahlili Kemenag RI secara umum (domain-agnostic) dengan Read-Before-Write."
    ),
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ExtractRequest(BaseModel):
    tafsir_tahlili: str = Field(..., min_length=30, description="Teks Tafsir Tahlili asli Kemenag RI")
    surah_number: Optional[int] = Field(None, ge=1, le=114)
    ayah_number: Optional[int] = Field(None, ge=1)
    ayah_end: Optional[int] = Field(None, ge=1, description="Opsional: nomor ayat akhir untuk tafsir multi-ayat")
    surah_name: Optional[str] = None
    arab: Optional[str] = None
    transliteration: Optional[str] = None
    translation: Optional[str] = None
    tafsir_ringkas: Optional[str] = None
    save_to_neo4j: bool = Field(default=False, description="Simpan/MERGE hasil ekstraksi ke graf Neo4j lokal")


@app.get("/")
def read_root():
    try:
        stats = get_graph_summary()
    except Exception as e:
        stats = {"error": str(e)}
    return {
        "message": "Knowledge Graph Tafsir Al-Qur'an API (Neo4j Terpadu)",
        "status": "running",
        "neo4j_summary": stats,
    }


@app.get("/api/stats")
def api_stats():
    try:
        return get_graph_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca statistik Neo4j: {e}")


@app.get("/api/topics")
def api_topics():
    try:
        return list_topics()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca topik dari Neo4j: {e}")


@app.get("/api/ayat")
def api_list_ayat(
    topik: Optional[str] = Query(None, description="Filter nama topik, misal Astronomi atau Oseanografi"),
    q: Optional[str] = Query(None, description="Kata kunci pencarian surah, ayat, terjemahan, atau konsep"),
):
    try:
        return list_ayat(topik=topik, q=q)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca daftar ayat dari Neo4j: {e}")


@app.get("/api/ayat/{surah}/{ayat}")
def api_get_ayat_detail(surah: int, ayat: int):
    try:
        detail = get_ayat_detail(surah, ayat)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca detail ayat dari Neo4j: {e}")
    if not detail:
        raise HTTPException(status_code=404, detail=f"Ayat QS. {surah}:{ayat} tidak ditemukan di Neo4j.")

    # Jika tafsir mencakup rentang beberapa ayat (multi-ayat), sertakan rincian tiap ayat dari quran-json
    ayah_start = detail.get("ayah_number")
    ayah_end = detail.get("ayah_end")
    verses_range = []
    if ayah_start and ayah_end and int(ayah_end) > int(ayah_start):
        for a_no in range(int(ayah_start), int(ayah_end) + 1):
            vd = get_verse_detail(int(surah), a_no)
            if vd:
                verses_range.append({
                    "ayah_number": a_no,
                    "arab": vd.get("text", ""),
                    "transliteration": vd.get("transliteration", ""),
                    "translation": vd.get("translation", ""),
                })
    detail["verses_range"] = verses_range
    return detail


@app.get("/api/graph/global")
def api_global_graph(
    topik: Optional[str] = Query(None, description="Filter topik tertentu, atau kosong/'all' untuk seluruh graf"),
    include_concepts: bool = Query(True, description="Sertakan node (:Konsep) bersama antar-ayat"),
):
    try:
        return get_global_graph(topik=topik, include_concepts=include_concepts)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca Knowledge Graph global dari Neo4j: {e}")


@app.get("/api/graph/paths/{surah}/{ayat}")
def api_thematic_paths(surah: int, ayat: int):
    """
    Endpoint khusus untuk integrasi GraphRAG (Khairul) dan evaluasi Cascading Error:
    mengembalikan daftar thematic paths dari root (:Tafsir) beserta ayat-ayat terkait.
    """
    try:
        detail = get_ayat_detail(surah, ayat)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal membaca thematic paths: {e}")
    if not detail:
        raise HTTPException(status_code=404, detail=f"Ayat QS. {surah}:{ayat} tidak ditemukan di Neo4j.")
    return {
        "ref": detail["ref"],
        "label": detail.get("label"),
        "topics": [t["name"] for t in detail.get("topics_list", [])],
        "main_object": detail.get("main_object"),
        "thematic_paths": detail.get("thematic_paths", []),
        "related_verses": detail.get("related_verses", []),
    }


@app.post("/api/extract")
def api_extract_tafsir(payload: ExtractRequest):
    """
    Uji ekstraksi Knowledge Graph secara umum (berlaku untuk tema apa saja: syariah,
    warisan, keluarga, akhlak, sains, dll.) dengan mekanisme Read-Before-Write ke Neo4j.
    """
    try:
        existing_ctx = get_existing_graph_context(max_concepts=200)
    except Exception:
        existing_ctx = {"topics": [], "concepts": [], "relation_types": []}

    verse_hint = None
    if payload.surah_number and payload.ayah_number:
        s_name = payload.surah_name or SURAH_NAMES.get(payload.surah_number, f"Surah {payload.surah_number}")
        arab = payload.arab or ""
        latin = payload.transliteration or ""
        trans = payload.translation or ""
        if not arab or not trans:
            vd = get_verse_detail(payload.surah_number, payload.ayah_number)
            if vd:
                s_name = payload.surah_name or vd.get("surah_name") or s_name
                arab = arab or vd.get("text", "")
                latin = latin or vd.get("transliteration", "")
                trans = trans or vd.get("translation", "")
        verse_hint = {
            "surah_number": payload.surah_number,
            "ayah_number": payload.ayah_number,
            "ayah_end": payload.ayah_end,
            "surah_name": s_name,
            "arab": arab,
            "transliteration": latin,
            "translation": trans,
        }

    try:
        extracted = extract_knowledge_graph(
            tafsir_tahlili=payload.tafsir_tahlili,
            verse_hint=verse_hint,
            existing_graph=existing_ctx,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal mengekstrak Knowledge Graph: {e}")

    saved_info = None
    if payload.save_to_neo4j:
        vi = extracted.verse_info
        s_num = (verse_hint or {}).get("surah_number") or (vi.surah_number if vi else None)
        a_num = (verse_hint or {}).get("ayah_number") or (vi.ayah_number if vi else None)
        if not s_num or not a_num:
            raise HTTPException(
                status_code=400,
                detail="Nomor surah & ayat tidak terdeteksi; isi surah_number & ayah_number agar dapat disimpan ke Neo4j.",
            )
        item = {
            "surah_number": int(s_num),
            "ayah_number": int(a_num),
            "ayah_end": (verse_hint or {}).get("ayah_end") or (vi.ayah_end if vi else None),
            "surah_name": (verse_hint or {}).get("surah_name") or (vi.surah_name if vi else SURAH_NAMES.get(int(s_num))),
            "arab": (verse_hint or {}).get("arab") or (vi.arabic if vi else "") or "",
            "transliteration": (verse_hint or {}).get("transliteration") or (vi.latin if vi else "") or "",
            "translation": (verse_hint or {}).get("translation") or (vi.terjemahan if vi else "") or "",
            "tafsir_ringkas": payload.tafsir_ringkas or "",
            "tafsir_tahlili": payload.tafsir_tahlili,
            "topic": extracted.topic,
        }
        saved_info = upsert_verse_graph(item, extracted)

    return {
        "extracted": extracted.model_dump(),
        "read_before_write_context": {
            "existing_topics_count": len(existing_ctx.get("topics", [])),
            "existing_concepts_count": len(existing_ctx.get("concepts", [])),
        },
        "saved_to_neo4j": payload.save_to_neo4j,
        "neo4j_result": saved_info,
    }
