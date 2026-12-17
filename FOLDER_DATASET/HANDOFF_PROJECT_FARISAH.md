# HANDOFF PROYEK PENELITIAN — QURANIC TAFSIR KNOWLEDGE GRAPH DATASET (114 SURAH / 6.236 AYAT)

Dokumen ini merupakan ringkasan lengkap seluruh progres yang telah dikerjakan sebelumnya beserta panduan teknis untuk **dilanjutkan langsung di Antigravity pada laptop Farisah (ASUS VivoBook Ryzen)**.

---

## 1. Konteks Penelitian & Pembagian Peran

Berdasarkan arahan terbaru dari dosen pembimbing, cakupan penelitian diperluas dari sebelumnya hanya **50 ayat kauniyah (fenomena alam)** menjadi **seluruh Tafsir Al-Qur'an resmi Kementerian Agama RI (114 Surah / 6.236 Ayat)** dari **https://quran.kemenag.go.id/**.

### Pembagian Peran Tim
1. **Proyek Farisah (Fokus Dokumen Ini):**
   - Membangun **Quranic Tafsir Knowledge Graph Dataset** secara sistematis mengikuti alur penelitian dosen:
     `Korpus Tafsir Kemenag (6.236 ayat)` → `Preprocessing & Chunking` → `Ekstraksi Paralel Dual-LLM (Qwen4-35B & Gemma4-31B via DeepTalk API)` → `Cross-Model Validation` → `Validasi Pakar Tafsir` → `Output 4 Format (JSONL · CSV · RDF · Neo4j)`.
2. **Proyek Irul (Chatbot GraphRAG — Sudah Berjalan untuk 51 Ayat & Siap Diintegrasikan ke Dataset Baru):**
   - Sistem **Conversational Agent (AskQur'an Online)** berbasis Next.js 15, Neo4j Desktop, Local Vector DB (`Xenova/paraphrase-multilingual-MiniLM-L12-v2`, Cosine Similarity Top-3 ayat berbeda), Zero-Shot baseline, Live Pipeline Trace + timer, serta Login & Riwayat Chat Supabase (Prisma ORM).
   - Nantinya, Knowledge Graph Neo4j hasil akhir Farisah akan langsung dikonsumsi oleh chatbot GraphRAG milik Irul.

---

## 2. Apa Saja yang SUDAH Selesai Dikerjakan (100% Terverifikasi)

### Tahap 1 — Pengambilan & Audit Korpus Resmi Kemenag RI (`FOLDER_DATASET`) — **SELESAI 100%**
Seluruh isi Al-Qur'an dan tafsir asli dari **https://quran.kemenag.go.id/** (`https://web-api.qurankemenag.net/quran-tafsir`) sudah berhasil diunduh, dibersihkan dari sisa tag HTML, dan diaudit kelengkapannya.

#### Daftar File di `FOLDER_DATASET/`
| File | Ukuran | Fungsi |
| :--- | :--- | :--- |
| `Dataset_KG_Quran_6236.json` | `18,04 MB` | Dataset utama format JSON Array (**114 surah / 6.236 ayat**), skema selaras `quran_ayat_kauniyah_50_final.json`. |
| `Dataset_KG_Quran_6236.jsonl` | `17,54 MB` | Format **JSON Lines** (1 baris = 1 ayat), hemat RAM & siap untuk *streaming/checkpoint* ekstraksi LLM. |
| `dataset_summary.json` | `~15 KB` | Laporan statistik lengkap dan rincian jumlah ayat dari Surah 1 (`Al-Fatihah`) hingga Surah 114 (`An-Nas`). |
| `fetch_kemenag_6236.mjs` | Skrip Node.js | Skrip pengunduh resmi API Kemenag RI (retry otomatis + verifikasi jumlah ayat per surah). |
| `verify_dataset.mjs` | Skrip Node.js | Skrip audit integritas 6.236 ayat. |
| `test_deeptalk.py` | Skrip Python (Dosen) | Contoh resmi dari dosen untuk uji koneksi DeepTalk API (`qwen4-35b` / ubah ke `gemma4-31b`). |
| `contoh_ekstraksi_kg_dosen.py` | Skrip Python (Dosen) | Contoh resmi dari dosen: *system prompt*, skema JSON triple, loop `qwen4-35b` & `gemma4-31b`, serta pencatatan latency & token. |
| `README.md` | Dokumentasi | Ringkasan isi folder dan skema data. |
| `HANDOFF_PROJECT_FARISAH.md` | Dokumen ini | Panduan lengkap lanjutan pengerjaan di Antigravity laptop Farisah. |

#### Hasil Audit Integritas Data (`verify_dataset.mjs`)
- **Total Surah Unik:** `114` (`QS. Al-Fatihah` s.d. `QS. An-Nas`)
- **Total Ayat (`.json` & `.jsonl`):** `6.236`
- **Duplikat Referensi (`surah:ayat`):** `0`
- **Field Kosong (`arab`, `translation`, `tafsir_ringkas`, `tafsir_tahlili`):** `0 / 6.236` (100% terisi asli Kemenag RI, tanpa ringkasan AI)
- **Sisa Tag HTML:** `0`

#### Struktur JSON Setiap Record (13 Field)
```json
{
  "surah_number": 1,
  "ayah_number": 1,
  "surah_name": "Al-Fatihah",
  "juz": 1,
  "page": 1,
  "location": "Makkiyah",
  "topic": "Umum",
  "arab": "بِسْمِ اللّٰهِ الرَّحْمٰنِ الرَّحِيْمِ",
  "transliteration": "Bismillāhir-raḥmānir-raḥīm(i).",
  "translation": "Dengan nama Allah Yang Maha Pengasih lagi Maha Penyayang.",
  "tafsir_ringkas": "...",
  "tafsir_tahlili": "...",
  "source": "Qur'an Kementerian Agama RI (https://quran.kemenag.go.id/)"
}
```
*(Catatan: 48 ayat kauniyah dari proyek sebelumnya tetap mempertahankan label `topic`-nya seperti `Meteorologi`, `Hidrologi`, `Astronomi`, `Geologi`, `Oseanografi`, `Biologi`, `Botani`; sisanya diberi nilai awal `"Umum"`.)*

#### Temuan Penting dari Audit Korpus (Sangat Berguna untuk Hemat Token!)
- Di situs resmi Kemenag, ada beberapa ayat berurutan yang memiliki **teks `tafsir_tahlili` yang persis sama** (misalnya `Al-Baqarah: 128–129`, `Al-Baqarah: 149–150`, `Ar-Rahman: 19–20`, `Al-Mu'minun: 12–14`, dll.).
- Dari **6.236 ayat**, terdapat **5.458 unit `tafsir_tahlili` unik** dan **778 ayat berurutan** yang `tafsir_tahlili`-nya duplikat (±12,5%).
- **Keputusan Desain:**
  - File korpus mentah (`Dataset_KG_Quran_6236.json` / `.jsonl`) **tetap disimpan utuh per 1 ayat (6.236 baris)** sesuai web Kemenag karena teks Arab, terjemahan, dan *Tafsir Ringkas* berbeda per ayat.
  - Pada **Tahap 2 (Preprocessing untuk ekstraksi LLM)**, disarankan mengelompokkan ayat berurutan yang `tafsir_tahlili`-nya sama persis menjadi **1 unit ekstraksi** (sambil menyimpan daftar seluruh `ayah_numbers`, misal `[128, 129]`), sehingga **menghemat ±12,5% kuota DeepTalk API (sekitar 3–5 juta token)** dan mencegah triple duplikat!

---

## 3. Spesifikasi Akses DeepTalk API dari Dosen (WAJIB DIPATUHI)

Dosen telah menyediakan akses server LLM Cloud khusus penelitian (**TIDAK perlu install Ollama atau download model lokal di laptop Farisah**):

- **Base URL:** `https://llms.deeptalk.id/v1` *(kompatibel dengan OpenAI Python/Node SDK)*
- **API Key:** Simpan **HANYA** di file `.env` lokal (`DEEPTALK_API_KEY="ISI_API_KEY_DARI_DOSEN"`). **JANGAN pernah diunggah ke GitHub / repositori publik dan jangan dibagikan ke pihak lain!**
- **Model yang Tersedia (Dipakai Keduanya Secara Paralel):**
  1. `qwen4-35b` → menghasilkan **Dataset A**
  2. `gemma4-31b` → menghasilkan **Dataset B**
- **Batas Penggunaan (Wajib Dipasang Rate Limiter di Skrip!):**
  - **Requests per Minute (RPM):** maks. `30`
  - **Tokens per Minute (TPM):** maks. `30.000`
  - **Maksimal request bersamaan (*concurrency*):** `2` *(ideal: 1 worker ke `qwen4-35b` & 1 worker ke `gemma4-31b`, atau antrean terkendali)*
  - **Masa berlaku API Key:** `90 hari`
  - **Alokasi awal token:** `50.000.000` (50 juta token)
- **Estimasi Pemakaian Token:**
  - ±1.500–2.500 token per unit tafsir × 2 model ≈ **25–35 juta token** untuk seluruh Al-Qur'an (lebih hemat lagi jika memakai deduplikasi 5.458 unit tafsir unik!).
- **Aturan Wajib Eksekusi:**
  1. **Uji sampel kecil dulu** (misal Surah 1 `Al-Fatihah` 7 ayat + beberapa ayat panjang dari Surah 2 `Al-Baqarah` = 10–20 ayat) untuk mengecek kualitas JSON, kepatuhan kutipan bukti, dan rata-rata token per ayat sebelum jalan massal.
  2. **Auto-save / Checkpoint per unit ke `.jsonl`:** setiap selesai 1 unit langsung `append` ke file `.jsonl` agar jika koneksi putus atau laptop dimatikan, tinggal *resume* tanpa membakar token ulang.
  3. **Catat `usage.prompt_tokens`, `usage.completion_tokens`, dan `usage.total_tokens`** di log untuk memantau sisa kuota 50 juta token.

---

## 4. Roadmap Tahap Lanjutan (Yang Akan Dikerjakan di Laptop Farisah)

Mengikuti persis **2 gambar diagram alur penelitian dari dosen**:

### Tahap 2 — Preprocessing & Sentence-Aware Chunking (`02_preprocess_chunks.py`)
- Membaca `Dataset_KG_Quran_6236.jsonl`.
- (Opsional/Direkomendasikan) Mendeteksi rentang ayat berurutan dengan `tafsir_tahlili` identik → menghasilkan **5.458 unit tafsir unik** sambil tetap menyimpan array `ayah_numbers` dan `tafsir_ringkas` masing-masing ayat.
- Melakukan **Sentence-Aware Chunking** (pemotongan berbasis **kalimat utuh**, TIDAK memotong di tengah kata!):
  - Gunakan ukuran chunk cukup besar (**±1.800–2.400 karakter**) dengan overlap 1 kalimat utuh agar `qwen4-35b` & `gemma4-31b` hemat token dan tidak kehilangan konteks kalimat.
  - Setiap chunk menyimpan metadata: `chunk_id`, `unit_ref` (misal `"2:128-129"` atau `"1:1"`), `surah_number`, `surah_name`, `ayah_numbers`, `tafsir_source` (`"Tafsir Tahlili Kemenag RI"`), `text`.
- **Output:** `output/02_chunks_tafsir.jsonl`.

### Tahap 3 — Ekstraksi Paralel Dual-LLM (`03_extract_dual_llm.py`)
- Mengirim setiap chunk secara independen ke **`qwen4-35b`** (→ `output/03a_dataset_qwen4_35b.jsonl`) dan **`gemma4-31b`** (→ `output/03b_dataset_gemma4_31b.jsonl`) menggunakan Python `openai` SDK (`OpenAI(base_url="https://llms.deeptalk.id/v1", api_key=...)`).
- **Wajib terapkan:**
  - Token-bucket / sliding-window rate limiter (`RPM ≤ 25` aman di bawah 30, `TPM ≤ 26.000` aman di bawah 30.000, `concurrency ≤ 2`).
  - Retry otomatis dengan *exponential backoff* bila kena HTTP 429 / timeout.
  - Resume otomatis (membaca `chunk_id` yang sudah tersimpan di file `.jsonl` agar tidak pernah memproses ulang chunk yang sudah selesai).
  - Flag CLI `--limit N` atau `--surah 1` untuk uji sampel kecil dulu!
- **Wajib ikuti pola resmi dari `contoh_ekstraksi_kg_dosen.py`:**
  - Konfigurasi client: `base_url="https://llms.deeptalk.id/v1"`, `timeout=300`, `max_retries=2`, `temperature=0.1`, `max_tokens=4096`.
  - Input per chunk mengikuti pola `{"surah": ..., "ayah": ..., "tafsir_source": "Tafsir Tahlili Kemenag RI", "tafsir_text": ...}`.
  - Catat `latency_seconds` dan `usage` (`input_tokens`, `output_tokens`, `total_tokens`) pada setiap hasil ekstraksi seperti di skrip dosen.
  - **Skema Output JSON Resmi dari Dosen (`contoh_ekstraksi_kg_dosen.py`):**
    ```json
    {
      "surah": "Al-Fatihah",
      "ayah": "2",
      "tafsir_source": "Tafsir Tahlili Kemenag RI",
      "triples": [
        {
          "subject": "...",
          "subject_type": "...",
          "predicate": "...",
          "object": "...",
          "object_type": "...",
          "evidence": "..."
        }
      ]
    }
    ```
    *(Pertahankan persis nama field dari dosen: `surah`, `ayah`, `tafsir_source`, dan `triples` dengan `subject`, `subject_type`, `predicate`, `object`, `object_type`, `evidence`; boleh menambahkan metadata luar seperti `model`, `chunk_id`, `surah_number`, `ayah_numbers`, `latency_seconds`, `usage`.)*

### Tahap 4 — Cross-Model Validation & Persiapan Validasi Pakar Tafsir (`04_cross_validate.py`)
Membandingkan **Dataset A (`qwen4-35b`)** vs **Dataset B (`gemma4-31b`)** secara otomatis:
1. **Entity Alignment:** Normalisasi huruf/tanda baca/sinonim (misal `"Allah SWT"` ↔ `"Allah"`, `"Nabi Muhammad SAW"` ↔ `"Nabi Muhammad"`) + penyelarasan entitas antara kedua model.
2. **Evidence Verification (Anti-Halusinasi):** Mengecek secara programatik (*exact / fuzzy substring match*) apakah `evidence_quote` benar-benar ada di dalam teks asli Tafsir Kemenag. Triple yang kutipan buktinya tidak ditemukan ditandai `evidence_verified: false` (potensi halusinasi).
3. **Relation Agreement:**
   - `agreed` (*High-Confidence*): ditemukan oleh **kedua model** (`qwen4-35b` & `gemma4-31b`) DAN `evidence_verified: true`.
   - `qwen_only` / `gemma_only`: hanya ditemukan oleh salah satu model → masuk daftar prioritas tinjauan.
4. **Laporan Evaluasi Kuantitatif (Siap untuk Bab IV Skripsi):**
   - Jumlah entitas/triple Dataset A vs Dataset B, persentase *Inter-Model Agreement*, persentase *Evidence Verification Rate* per model.
5. **Lembar Validasi Pakar Tafsir:**
   - Mengekspor file CSV/Excel (`output/04_sampel_validasi_pakar.csv`) berisi sampel terstratifikasi (kolom: `surah`, `ayat`, `triple`, `evidence_quote`, `model_agreement`, `status_pakar`, `catatan_pakar`).

### Tahap 5 — Ekspor 4 Format Final (`05_export_kg_formats.py`)
Dari dataset tervalidasi, mengekspor **Quranic Tafsir Knowledge Graph Dataset** sesuai skema 5 simpul pada gambar dosen:
- **Skema 5 Simpul Graf Inti:**
  - `(:Ayat)` — 6.236 node (`ref`, `surah_number`, `surah_name`, `ayah_number`, `juz`, `location`, `arab`, `transliteration`, `translation`, `tafsir_ringkas`)
  - `(:Tafsir)` — unit tafsir Kemenag (`ref`, `surah_number`, `ayah_start`, `ayah_end`, `tafsir_tahlili`, `source`)
  - `(:Entitas)` — entitas unik ternormalisasi lintas ayat (`key`, `label`, `type`, `verse_refs`)
  - `(:Konsep)` — konsep unik ternormalisasi lintas ayat (`key`, `label`, `category`, `verse_refs`)
  - `(:Bukti)` — kutipan bukti tekstual asli terverifikasi (`id`, `quote`, `surah_number`, `ayah_numbers`, `tafsir_source`, `verified`)
  - Relasi: `(:Ayat)-[:MEMILIKI_TAFSIR]->(:Tafsir)`, `(:Tafsir)-[:MENGANDUNG_ENTITAS]->(:Entitas)`, `(:Tafsir)-[:MEMBAHAS_KONSEP]->(:Konsep)`, `(:Tafsir)-[:DIDUKUNG_BUKTI]->(:Bukti)`, `(:Ayat)-[:MEMILIKI_BUKTI]->(:Bukti)`, serta relasi semantik dinamis antar `(:Entitas)` dan `(:Konsep)` dengan properti `verse_refs`, `agreement_status`, `evidence_id`.
- **4 Format Output Wajib:**
  1. **JSONL:** `output/final/quran_tafsir_kg.jsonl`
  2. **CSV:** `output/final/csv/nodes_*.csv` & `edges_*.csv`
  3. **RDF (Turtle `.ttl`):** `output/final/quran_tafsir_kg.ttl`
  4. **Neo4j Import Script:** `output/final/import_neo4j_6236.py` (memakai batch `UNWIND` Cypher agar impor puluhan ribu node ke Neo4j Desktop berjalan cepat dalam hitungan detik).

---

## 5. Catatan Teknis Khusus Laptop Farisah (ASUS VivoBook Ryzen)

1. **Matikan Neo4j Desktop** selama Tahap 2–4 (ekstraksi Python ke DeepTalk API) agar RAM tidak terpakai 2–4 GB oleh Java/Neo4j. Neo4j baru dinyalakan pada Tahap 5 saat impor graf.
2. **Jangan render seluruh 6.236 ayat sekaligus** di browser / Neo4j Browser (batasi `LIMIT 50` atau tampilkan subgraf per surah/ayat saja agar browser tidak *lag*).
3. **Pastikan `.env` masuk `.gitignore`** agar `DEEPTALK_API_KEY` tidak pernah terbocor ke GitHub.

---

## 6. Prompt Siap Pakai untuk Antigravity di Laptop Farisah

Saat membuka folder `FOLDER_DATASET` di Antigravity pada laptop Farisah, cukup salin dan kirim prompt ini:

> Saya ingin melanjutkan proyek penelitian **Quranic Tafsir Knowledge Graph Dataset (114 Surah / 6.236 Ayat)**.
> Tolong baca terlebih dahulu file `HANDOFF_PROJECT_FARISAH.md` di folder ini sampai tuntas agar paham seluruh progres yang sudah selesai (`Dataset_KG_Quran_6236.json` & `.jsonl` sudah lengkap 6.236 ayat, 0 kosong) dan spesifikasi **DeepTalk API** dari dosen (`https://llms.deeptalk.id/v1`, model `qwen4-35b` & `gemma4-31b`, limit `RPM: 30`, `TPM: 30.000`, `concurrency: 2`, kuota `50 juta token`).
>
> Kita kerjakan bertahap dan aman (jangan langsung tembak 6.236 ayat sebelum uji sampel kecil!):
> 1. Siapkan environment Python (`.env.example`, `.gitignore`, `requirements.txt` dengan `openai`, `neo4j`, `rdflib`, `python-dotenv`, `tqdm`).
> 2. Bangun skrip **Tahap 2 (`02_preprocess_chunks.py`)** dengan *sentence-aware chunking* dan deduplikasi 5.458 unit `tafsir_tahlili` unik.
> 3. Bangun skrip **Tahap 3 (`03_extract_dual_llm.py`)** mengikuti persis *system prompt*, parameter (`timeout=300`, `temperature=0.1`, `max_tokens=4096`), dan skema JSON output pada `contoh_ekstraksi_kg_dosen.py`, ditambah rate limiter ketat, auto-save checkpoint `.jsonl`, dan mode `--surah 1` untuk uji coba awal pada QS. Al-Fatihah (7 ayat) dulu agar kita bisa cek kualitas hasil `qwen4-35b` vs `gemma4-31b` serta pemakaian tokennya.
> 4. Setelah uji coba sampel lolos, lanjut bangun **Tahap 4 (`04_cross_validate.py`)** dan **Tahap 5 (`05_export_kg_formats.py`)** untuk ekspor `JSONL`, `CSV`, `RDF (.ttl)`, dan impor `Neo4j`.
