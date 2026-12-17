# TafsirIlmi — Eksplorasi Ayat Kauniyah & Knowledge Graph

Sistem informasi untuk mengeksplorasi ayat-ayat Al-Qur'an yang tafsirnya menjelaskan
fenomena dan peristiwa alam (ayat kauniyah), dilengkapi rincian tafsir dari Kemenag RI
dan Knowledge Graph yang memvisualisasikan rantai konsep ilmiah setiap ayat.

## Dataset
- **30 ayat kauniyah** dari `backend/data/quran_ayat_kauniyah.json`
- **5 bidang sains:** Meteorologi, Hidrologi, Astronomi, Geologi, Oseanografi
- **3 jenis tafsir per ayat:** Tafsir Ilmi (fenomena alam), Tafsir Ringkas, Tafsir Tahlili

## Arsitektur
- **Backend:** FastAPI (read-only API), Groq LLM (untuk membuat Knowledge Graph admin-only), Supabase
- **Frontend:** Next.js 16 (Turbopack, React 19, Tailwind CSS v4, ReactFlow)
- **Database:** Supabase (PostgreSQL) — tabel `topics`, `tafsir`, `nodes`, `edges`

## Cara Setup & Jalankan

### 1. Migrasi Database Supabase
Buka Supabase Dashboard → SQL Editor, lalu jalankan file:
- `supabase-schema.sql` (jika database masih kosong / baru)
- `supabase-migration-ayat-kauniyah.sql` (jika database sudah ada dari versi lama)

### 2. Import Dataset ke Supabase
```bash
cd backend
pip install fastapi uvicorn groq supabase python-dotenv pydantic
python import_dataset.py          # import semua ayat + buat Knowledge Graph via AI
python import_dataset.py --no-llm # simpan data ayat saja tanpa Knowledge Graph
python import_dataset.py --force  # buat ulang semua Knowledge Graph
python import_dataset.py --reset  # + hapus data lama yang bukan dari dataset
```

### 3. Jalankan Backend
```bash
cd backend
uvicorn main:app --reload --port 8000
```

### 4. Jalankan Frontend
```bash
cd frontend
pnpm install
pnpm dev
```

## Halaman Frontend
| URL | Deskripsi |
|---|---|
| `/` | Beranda — pengantar sistem |
| `/eksplorasi` | Daftar 30 ayat kauniyah, filter per topik, pencarian |
| `/eksplorasi/:surah/:ayat` | Rincian satu ayat: teks Arab, transliterasi, terjemahan, 3 jenis tafsir, Knowledge Graph |
| `/visualisasi` | Peta Global (semua ayat ↔ topik ↔ objek) & Graph per ayat |

## API Backend (Read-Only)
| Endpoint | Deskripsi |
|---|---|
| `GET /api/topics` | Daftar semua bidang sains |
| `GET /api/ayat` | Daftar semua ayat kauniyah (filter: `?topik=Meteorologi`, `?q=hujan`) |
| `GET /api/ayat/:surah/:ayat` | Detail ayat + Knowledge Graph (nodes & edges) |
