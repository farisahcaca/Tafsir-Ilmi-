# -*- coding: utf-8 -*-
"""
Modul Ekspor Evaluasi Manual Skripsi (Excel .xlsx & CSV)
=========================================================
Membaca Knowledge Graph terpadu dari Neo4j lokal + log ekstraksi
`backend/data/extraction_log.json`, lalu menghasilkan lembar kerja evaluasi
manual lengkap untuk kebutuhan BAB 4 skripsi Farisah:

  1. Sheet `Evaluasi_Node_Relasi`  : Evaluasi akurasi Node, Relasi dinamis,
                                     dan Deskripsi terhadap Tafsir Tahlili asli.
  2. Sheet `Cascading_Error`       : Pengukuran Cascading Error Rate berdasarkan
                                     posisi error pertama dari root (:Tafsir)
                                     pada thematic path (top-down).
  3. Sheet `Entity_Linking_Recall` : Pengukuran Entity Linking Recall (seberapa
                                     banyak ayat yang berhasil mencantol ke graf
                                     eksisting vs membentuk graf terpisah).
  4. Sheet `Ringkasan_Error_Analysis`: Dashboard rumus Excel otomatis & tabel
                                     kategorisasi Error Analysis.

Cara menjalankan (dari folder backend/):
    python export_evaluation.py
"""

import csv
import json
import os
import sys
from collections import deque

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from neo4j_service import (  # noqa: E402
    close_driver,
    get_ayat_detail,
    get_graph_summary,
    list_ayat,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "data", "extraction_log.json")
OUT_XLSX = os.path.join(BASE_DIR, "data", "evaluasi_manual_50_ayat.xlsx")
OUT_CSV_DIR = os.path.join(BASE_DIR, "data", "evaluasi_csv")


HEADER_FILL = PatternFill("solid", fgColor="0F766E")
SUBHEADER_FILL = PatternFill("solid", fgColor="CCFBF1")
INPUT_FILL = PatternFill("solid", fgColor="FEF9C3")
FORMULA_FILL = PatternFill("solid", fgColor="E0F2FE")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
BODY_FONT = Font(name="Calibri", size=10, color="0F172A")
THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def _style_header(ws, row_idx: int, col_count: int):
    ws.row_dimensions[row_idx].height = 28
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER


def _bfs_ordered_edges(root_id: str, nodes: list[dict], edges: list[dict]) -> list[tuple[int, dict]]:
    """Urutkan edges dari root (:Tafsir) secara top-down BFS beserta level kedalamannya."""
    adj: dict[str, list[dict]] = {}
    for e in edges:
        adj.setdefault(e["source_node_id"], []).append(e)

    depth_of: dict[str, int] = {root_id: 0}
    queue = deque([root_id])
    ordered: list[tuple[int, dict]] = []
    seen_edge_ids: set[str] = set()

    while queue:
        curr = queue.popleft()
        d = depth_of[curr]
        for e in adj.get(curr, []):
            eid = e["id"]
            if eid in seen_edge_ids:
                continue
            seen_edge_ids.add(eid)
            tgt = e["target_node_id"]
            ordered.append((d + 1, e))
            if tgt not in depth_of:
                depth_of[tgt] = d + 1
                queue.append(tgt)

    # Tambahkan sisa edge bila ada yang belum terkunjungi
    for e in edges:
        if e["id"] not in seen_edge_ids:
            ordered.append((99, e))
            seen_edge_ids.add(e["id"])

    return ordered


def _max_path_depth(paths: list[str]) -> int:
    if not paths:
        return 0
    return max(p.count("->") for p in paths)


def _write_csv(path: str, headers: list[str], rows: list[list]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)


def main():
    print("=" * 70)
    print("  EKSPOR LEMBAR EVALUASI MANUAL SKRIPSI (NEO4J -> EXCEL & CSV)")
    print("=" * 70)

    log_by_ref: dict[str, dict] = {}
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            raw_log = json.load(f)
            if isinstance(raw_log, list):
                for entry in raw_log:
                    if entry.get("ref"):
                        log_by_ref[entry["ref"]] = entry

    try:
        summary = get_graph_summary()
        ayat_rows = list_ayat()
        if not ayat_rows:
            print("[!] Belum ada data ayat di Neo4j. Jalankan import_dataset.py terlebih dahulu.")
            return

        details_by_ref: dict[str, dict] = {}
        for a in ayat_rows:
            d = get_ayat_detail(int(a["surah_number"]), int(a["ayah_number"]))
            if d:
                details_by_ref[d["ref"]] = d
    finally:
        close_driver()

    # Urutkan sesuai urutan pemrosesan (order_index) jika ada, fallback ke surah:ayat
    ordered_refs = sorted(
        details_by_ref.keys(),
        key=lambda r: (
            log_by_ref.get(r, {}).get("order_index", 9999),
            details_by_ref[r]["surah_number"],
            details_by_ref[r]["ayah_number"],
        ),
    )

    wb = openpyxl.Workbook()

    # =========================================================================
    # SHEET 1: Evaluasi_Node_Relasi (Akurasi Node, Relasi, & Deskripsi)
    # =========================================================================
    ws1 = wb.active
    ws1.title = "Evaluasi_Node_Relasi"
    h1 = [
        "No",
        "Ref_Ayat",
        "Surah_Ayat",
        "Depth_dari_Root",
        "Source_Node",
        "Relasi_Dinamis",
        "Target_Node",
        "Tipe_Target",
        "Deskripsi_Target",
        "Cuplikan_Tafsir_Tahlili_Kemenag",
        "Node_Akurat (1/0)",
        "Relasi_Akurat (1/0)",
        "Deskripsi_Akurat (1/0)",
        "Kategori_Error",
        "Catatan_Evaluator",
    ]
    ws1.append(h1)
    _style_header(ws1, 1, len(h1))

    csv1_rows = []
    row_no = 0
    for ref in ordered_refs:
        det = details_by_ref[ref]
        surah_ayat = det.get("label", f"Tafsir QS. {det['surah_name']}: {det['ayah_number']}")
        nodes = det["graph"]["nodes"]
        edges = det["graph"]["edges"]
        node_map = {n["id"]: n for n in nodes}
        root_id = f"Tafsir:{ref}"
        ordered_edges = _bfs_ordered_edges(root_id, nodes, edges)
        tahlili_snippet = (det.get("tafsir_tahlili") or "")[:1500]

        for depth, edge in ordered_edges:
            row_no += 1
            src = node_map.get(edge["source_node_id"], {})
            tgt = node_map.get(edge["target_node_id"], {})
            vals = [
                row_no,
                ref,
                surah_ayat,
                depth,
                src.get("label", edge["source_node_id"]),
                edge["relation"],
                tgt.get("label", edge["target_node_id"]),
                tgt.get("type", "Konsep"),
                tgt.get("deskripsi", ""),
                tahlili_snippet if depth == 1 else "",
                "",
                "",
                "",
                "",
                "",
            ]
            ws1.append(vals)
            csv1_rows.append(vals)
            r_idx = ws1.max_row
            for c_idx in range(1, len(h1) + 1):
                cell = ws1.cell(row=r_idx, column=c_idx)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=(c_idx in (9, 10, 15)))
                if c_idx in (11, 12, 13, 14, 15):
                    cell.fill = INPUT_FILL

    last_r1 = ws1.max_row
    ws1.freeze_panes = "A2"
    widths1 = [6, 10, 26, 14, 24, 22, 24, 14, 42, 48, 16, 16, 18, 22, 28]
    for i, w in enumerate(widths1, 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # SHEET 2: Cascading_Error (Posisi Error Pertama dari Root Top-Down)
    # =========================================================================
    ws2 = wb.create_sheet("Cascading_Error")
    h2 = [
        "No",
        "Ref_Ayat",
        "Surah_Ayat",
        "Topik_LLM",
        "Total_Node_Konsep",
        "Panjang_Path_Maks (N)",
        "Daftar_Thematic_Paths",
        "Ada_Error (1/0)",
        "Posisi_Error_Pertama (1..N, 0=Bebas Error)",
        "Rasio_Posisi_Error",
        "Tingkat_Cascading_Error (%)",
        "Catatan_Cascading",
    ]
    ws2.append(h2)
    _style_header(ws2, 1, len(h2))

    csv2_rows = []
    for idx, ref in enumerate(ordered_refs, 1):
        det = details_by_ref[ref]
        topics_str = ", ".join(t["name"] for t in det.get("topics_list", []))
        concept_cnt = sum(1 for n in det["graph"]["nodes"] if n["type"] in ("Konsep", "Objek Utama"))
        paths = det.get("thematic_paths") or []
        max_n = _max_path_depth(paths)
        paths_text = "\n".join(paths) if paths else "-"

        r_idx = idx + 1
        ratio_formula = f"=IF(OR(I{r_idx}=\"\",I{r_idx}=0,F{r_idx}=0),0,I{r_idx}/F{r_idx})"
        casc_formula = f"=IF(OR(I{r_idx}=\"\",I{r_idx}=0,F{r_idx}=0),0,(F{r_idx}-I{r_idx}+1)/F{r_idx})"

        vals = [
            idx,
            ref,
            det.get("label", ref),
            topics_str,
            concept_cnt,
            max_n,
            paths_text,
            "",
            "",
            ratio_formula,
            casc_formula,
            "",
        ]
        ws2.append(vals)
        csv2_rows.append([idx, ref, det.get("label", ref), topics_str, concept_cnt, max_n, " | ".join(paths), "", "", "", "", ""])

        for c_idx in range(1, len(h2) + 1):
            cell = ws2.cell(row=r_idx, column=c_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c_idx in (7, 12)))
            if c_idx in (8, 9, 12):
                cell.fill = INPUT_FILL
            elif c_idx in (10, 11):
                cell.fill = FORMULA_FILL
                cell.number_format = "0.0%"

    last_r2 = ws2.max_row
    sum_r2 = last_r2 + 2
    ws2.cell(row=sum_r2, column=3, value="RINGKASAN CASCADING ERROR").font = BOLD_FONT
    ws2.cell(row=sum_r2, column=8, value=f"=SUM(H2:H{last_r2})").font = BOLD_FONT
    ws2.cell(row=sum_r2, column=11, value=f"=AVERAGE(K2:K{last_r2})").font = BOLD_FONT
    ws2.cell(row=sum_r2, column=11).number_format = "0.00%"
    ws2.freeze_panes = "A2"
    widths2 = [6, 10, 26, 18, 16, 18, 60, 15, 22, 18, 22, 28]
    for i, w in enumerate(widths2, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # SHEET 3: Entity_Linking_Recall (Read-Before-Write Linking Audit)
    # =========================================================================
    ws3 = wb.create_sheet("Entity_Linking_Recall")
    h3 = [
        "Urutan_Masuk",
        "Ref_Ayat",
        "Surah_Ayat",
        "Topik_Referensi_Dataset",
        "Topik_Prediksi_LLM",
        "Topik_Eksisting_Sebelum",
        "Konsep_Eksisting_Sebelum",
        "Topik_Tercantol_Neo4j",
        "Konsep_Tercantol_Neo4j",
        "Konsep_Baru_Dibuat",
        "Tercantol_Otomatis (1/0)",
        "Seharusnya_Terhubung_GT (1/0)",
        "Berhasil_Terhubung_TP (1/0)",
        "Catatan_Linking",
    ]
    ws3.append(h3)
    _style_header(ws3, 1, len(h3))

    csv3_rows = []
    for idx, ref in enumerate(ordered_refs, 1):
        det = details_by_ref[ref]
        log = log_by_ref.get(ref, {})
        lt = log.get("linked_existing_topics") or det.get("linked_existing_topics") or []
        lc = log.get("linked_existing_concepts") or det.get("linked_existing_concepts") or []
        nc = log.get("new_concepts_created") or det.get("new_concepts_created") or []
        linked_flag = 1 if (lt or lc) else 0
        pred_topics = log.get("predicted_topics") or [t["name"] for t in det.get("topics_list", [])]

        vals = [
            log.get("order_index", idx),
            ref,
            det.get("label", ref),
            det.get("reference_topic") or log.get("reference_topic") or "-",
            ", ".join(pred_topics),
            log.get("existing_topics_before", ""),
            log.get("existing_concepts_before", ""),
            ", ".join(lt) if lt else "-",
            ", ".join(lc) if lc else "-",
            ", ".join(nc) if nc else "-",
            linked_flag,
            "",
            "",
            "",
        ]
        ws3.append(vals)
        csv3_rows.append(vals)
        r_idx = ws3.max_row
        for c_idx in range(1, len(h3) + 1):
            cell = ws3.cell(row=r_idx, column=c_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c_idx in (8, 9, 10, 14)))
            if c_idx in (12, 13, 14):
                cell.fill = INPUT_FILL

    last_r3 = ws3.max_row
    sum_r3 = last_r3 + 2
    ws3.cell(row=sum_r3, column=3, value="RINGKASAN ENTITY LINKING").font = BOLD_FONT
    ws3.cell(row=sum_r3, column=11, value=f"=SUM(K2:K{last_r3})").font = BOLD_FONT
    ws3.cell(row=sum_r3, column=12, value=f"=SUM(L2:L{last_r3})").font = BOLD_FONT
    ws3.cell(row=sum_r3, column=13, value=f"=SUM(M2:M{last_r3})").font = BOLD_FONT
    ws3.cell(row=sum_r3 + 1, column=3, value="Entity Linking Recall (%) = TP / GT").font = BOLD_FONT
    recall_cell = ws3.cell(row=sum_r3 + 1, column=13, value=f"=IF(L{sum_r3}=0,0,M{sum_r3}/L{sum_r3})")
    recall_cell.font = BOLD_FONT
    recall_cell.fill = FORMULA_FILL
    recall_cell.number_format = "0.00%"

    ws3.freeze_panes = "A2"
    widths3 = [13, 10, 26, 20, 20, 16, 18, 22, 34, 34, 18, 22, 22, 28]
    for i, w in enumerate(widths3, 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    # =========================================================================
    # SHEET 4: Ringkasan_Error_Analysis (Dashboard Otomatis Skripsi)
    # =========================================================================
    ws4 = wb.create_sheet("Ringkasan_Error_Analysis")
    ws4.append(["Metrik Evaluasi Knowledge Graph Tafsir Al-Qur'an (Neo4j)", "Nilai", "Keterangan / Rumus"])
    _style_header(ws4, 1, 3)

    dashboard_rows = [
        ("Total Ayat Dievaluasi (Studi Kasus)", len(ordered_refs), "Jumlah node (:Tafsir) dalam Neo4j"),
        ("Total Node (:Topik) Unik", summary.get("total_topics", 0), "Hasil klasifikasi dinamis LLM (tanpa topic lock)"),
        ("Total Node (:Konsep) Unik", summary.get("total_concepts", 0), "Total entitas konsep dalam 1 graf terpadu"),
        ("Konsep Shared (Menghubungkan >=2 Ayat)", summary.get("shared_concepts", 0), "Bukti integrasi 1 Knowledge Graph terpadu"),
        ("Total Relasi (Edges) di Neo4j", summary.get("total_edges", 0), f"Tipe relasi unik: {len(summary.get('relation_types') or [])}"),
        ("Akurasi Node (%)", f"=IF(COUNT(Evaluasi_Node_Relasi!K2:K{last_r1})=0,0,AVERAGE(Evaluasi_Node_Relasi!K2:K{last_r1}))", "Rata-rata skor kolom Node_Akurat (Sheet 1)"),
        ("Akurasi Relasi Dinamis (%)", f"=IF(COUNT(Evaluasi_Node_Relasi!L2:L{last_r1})=0,0,AVERAGE(Evaluasi_Node_Relasi!L2:L{last_r1}))", "Rata-rata skor kolom Relasi_Akurat (Sheet 1)"),
        ("Akurasi Deskripsi vs Tafsir Tahlili (%)", f"=IF(COUNT(Evaluasi_Node_Relasi!M2:M{last_r1})=0,0,AVERAGE(Evaluasi_Node_Relasi!M2:M{last_r1}))", "Rata-rata skor kolom Deskripsi_Akurat (Sheet 1)"),
        ("Rata-rata Cascading Error Rate (%)", f"=AVERAGE(Cascading_Error!K2:K{last_r2})", "Dampak error berantai dari posisi error pertama (Sheet 2)"),
        ("Rasio Ayat Tercantol Otomatis (Sistem)", f"=IF(COUNT(Entity_Linking_Recall!K2:K{last_r3})=0,0,AVERAGE(Entity_Linking_Recall!K2:K{last_r3}))", "Proporsi ayat yang mencantol ke node Neo4j eksisting"),
        ("Entity Linking Recall (Manual GT) (%)", f"=Entity_Linking_Recall!M{sum_r3 + 1}", "TP / Seharusnya_Terhubung_GT (Sheet 3)"),
    ]

    for label, val, note in dashboard_rows:
        ws4.append([label, val, note])
        r_idx = ws4.max_row
        for c_idx in range(1, 4):
            cell = ws4.cell(row=r_idx, column=c_idx)
            cell.font = BOLD_FONT if c_idx == 2 else BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == 2 and isinstance(val, str) and val.startswith("="):
                cell.fill = FORMULA_FILL
                cell.number_format = "0.00%"

    # Tabel Error Analysis (COUNTIF terhadap kolom Kategori_Error di Sheet 1)
    ws4.append([])
    err_start = ws4.max_row + 1
    ws4.append(["Kategori Error Analysis (Isi di Kolom N Sheet 1)", "Jumlah Kejadian", "Penjelasan Kategori"])
    _style_header(ws4, err_start, 3)

    error_categories = [
        ("Salah Topik", "Topik prediksi LLM tidak sesuai dengan kandungan utama Tafsir Tahlili"),
        ("Salah Relasi", "Jenis atau arah relasi antar-node tidak sesuai logika tafsir"),
        ("Gagal Entity Linking", "Membuat node duplikat padahal konsep/topik setara sudah ada di Neo4j"),
        ("Over-Extraction", "Menambahkan detail insidental/non-utama yang tidak perlu menjadi node"),
        ("Under-Extraction", "Konsep utama penting di Tafsir Tahlili terlewat tidak diekstrak"),
        ("Halusinasi", "Node atau deskripsi berisi klaim yang tidak ada pada teks Tafsir Tahlili"),
    ]
    for cat, desc in error_categories:
        ws4.append([
            cat,
            f'=COUNTIF(Evaluasi_Node_Relasi!N2:N{last_r1},"{cat}")',
            desc,
        ])
        r_idx = ws4.max_row
        for c_idx in range(1, 4):
            cell = ws4.cell(row=r_idx, column=c_idx)
            cell.font = BOLD_FONT if c_idx == 2 else BODY_FONT
            cell.border = THIN_BORDER
            if c_idx == 2:
                cell.fill = FORMULA_FILL

    ws4.column_dimensions["A"].width = 44
    ws4.column_dimensions["B"].width = 18
    ws4.column_dimensions["C"].width = 58

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    wb.save(OUT_XLSX)

    _write_csv(os.path.join(OUT_CSV_DIR, "evaluasi_node_relasi.csv"), h1, csv1_rows)
    _write_csv(os.path.join(OUT_CSV_DIR, "evaluasi_cascading_error.csv"), h2, csv2_rows)
    _write_csv(os.path.join(OUT_CSV_DIR, "evaluasi_entity_linking_recall.csv"), h3, csv3_rows)

    print(f"[OK] File Excel evaluasi disimpan di : {OUT_XLSX}")
    print(f"[OK] File CSV evaluasi disimpan di   : {OUT_CSV_DIR}")
    print(f"     Total Ayat: {len(ordered_refs)} | Total Baris Edge Evaluasi: {row_no}")
    print("=" * 70)


if __name__ == "__main__":
    main()
