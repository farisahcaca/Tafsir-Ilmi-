# -*- coding: utf-8 -*-
"""
Model data Pydantic untuk ekstraksi Knowledge Graph Tafsir Al-Qur'an (Umum / Domain-Agnostic).
Mendukung berbagai topik tafsir (sains/kauniyah, syariah, warisan/faraidh, keluarga,
akhlak, akidah, sejarah, hewan, dll.), relasi dinamis, graf bercabang, serta tafsir multi-ayat.
"""

import re
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


def sanitize_relation_label(raw_rel: str) -> str:
    """
    Sanitasi nama relasi dinamis dari LLM menjadi format ':UPPER_SNAKE_CASE'
    yang aman untuk Cypher Neo4j (maksimal 4 kata agar rapi di graf).
    """
    cleaned = (raw_rel or "").strip().lstrip(":")
    cleaned = re.sub(r"[\s\-/]+", "_", cleaned)
    cleaned = re.sub(r"[^A-Za-z0-9_]", "", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_").upper()
    if not cleaned or cleaned[0].isdigit():
        return ":BERKAITAN_DENGAN"
    parts = cleaned.split("_")[:4]
    return ":" + "_".join(parts)


HANGING_WORDS = {
    "di", "ke", "dari", "dan", "yang", "pada", "untuk", "dengan",
    "atau", "sebagai", "menjadi", "dalam", "tentang", "oleh", "serta",
}


def clean_concept_label(raw_label: str, max_words: int = 4) -> str:
    """Jaga label node tetap ringkas (maks 2-4 kata) tanpa kata sambung menggantung."""
    text = re.sub(r"\s+", " ", (raw_label or "").strip())
    words = text.split()
    if len(words) > max_words:
        words = words[:max_words]
    while len(words) > 1 and words[-1].lower() in HANGING_WORDS:
        words.pop()
    return " ".join(words).strip()


class Node(BaseModel):
    label: str = Field(..., description="Nama entitas (Tafsir QS. ... atau Topik/Konsep ringkas 1-4 kata)")
    type: str = Field(default="Konsep", description="Tipe node: Tafsir, Topik, Objek Utama, atau Konsep")
    deskripsi: Optional[str] = Field(default="", description="Penjelasan konsep yang berakar dari teks tafsir")

    @model_validator(mode="before")
    @classmethod
    def clean_node(cls, values):
        if isinstance(values, dict):
            if "description" in values and not values.get("deskripsi"):
                values["deskripsi"] = values["description"]

            raw_label = str(values.get("label", "")).strip()
            node_type = str(values.get("type", "")).strip()

            is_tafsir_node = (
                node_type.lower() in {"tafsir", "ayat"}
                or raw_label.lower().startswith("tafsir qs")
                or raw_label.lower().startswith("qs.")
            )

            if is_tafsir_node:
                values["type"] = "Tafsir"
                if not raw_label.lower().startswith("tafsir"):
                    raw_label = f"Tafsir {raw_label}"
                values["label"] = raw_label
            else:
                values["label"] = clean_concept_label(raw_label, max_words=4)
                nt_low = node_type.lower()
                if nt_low == "objek utama":
                    values["type"] = "Objek Utama"
                elif "topik" in nt_low or nt_low == "kategori":
                    values["type"] = "Topik"
                else:
                    values["type"] = "Konsep"

            if not values.get("deskripsi"):
                values["deskripsi"] = ""
            if not values.get("type"):
                values["type"] = "Konsep"
        return values


class Edge(BaseModel):
    source_node: str = Field(..., description="Label node sumber")
    target_node: str = Field(..., description="Label node tujuan")
    relation: str = Field(..., description="Relasi semantik dinamis berformat :UPPER_SNAKE_CASE")

    @model_validator(mode="before")
    @classmethod
    def normalize_relation(cls, values):
        if isinstance(values, dict):
            raw_rel = str(values.get("relation", "")).strip()
            values["relation"] = sanitize_relation_label(raw_rel)
        return values


class VerseIdentification(BaseModel):
    surah_number: Optional[int] = Field(None, description="Nomor surah 1-114")
    surah_name: Optional[str] = Field(None, description="Nama surah, misal An-Nur")
    ayah_number: Optional[int] = Field(None, description="Nomor ayat awal yang dibahas")
    ayah_end: Optional[int] = Field(None, description="Nomor ayat akhir jika tafsir mencakup rentang beberapa ayat")
    reason: Optional[str] = Field(None, description="Alasan identifikasi ayat dari tafsir")
    arabic: Optional[str] = Field(None, description="Teks Arab ayat")
    latin: Optional[str] = Field(None, description="Transliterasi latin ayat")
    terjemahan: Optional[str] = Field(None, description="Terjemahan resmi Kemenag RI")
    label: Optional[str] = Field(None, description="Label ringkas misal 'Tafsir QS. An-Nur: 43'")


class ExtractedKnowledge(BaseModel):
    topic: str = Field(..., description="Topik utama pembahasan tafsir (umum, tidak dikunci domain tertentu)")
    topics: List[str] = Field(default_factory=list, description="Daftar seluruh topik yang dibahas tafsir (bisa >1 jika lintas tema)")
    main_object: Optional[str] = Field(default=None, description="Objek atau konsep inti yang menjadi pokok bahasan ayat/tafsir")
    verse_info: Optional[VerseIdentification] = Field(default=None, description="Informasi surah & ayat (atau rentang ayat)")
    existing_nodes_reused: List[str] = Field(default_factory=list, description="Label node Neo4j eksisting yang berhasil dipakai ulang (Read-Before-Write)")
    nodes: List[Node]
    edges: List[Edge]
