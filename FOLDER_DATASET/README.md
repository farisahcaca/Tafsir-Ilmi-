# FOLDER_DATASET — Korpus Tafsir Al-Qur'an Kemenag RI (114 Surah / 6.236 Ayat)

Dataset mentah resmi (Tahap 1: *Korpus Tafsir Al-Qur'an*) yang diambil langsung dari API resmi **Qur'an Kementerian Agama RI** (`https://quran.kemenag.go.id/` via `https://web-api.qurankemenag.net/quran-tafsir`) untuk penelitian pembuatan **Quranic Tafsir Knowledge Graph Dataset** (`qwen4-35b` + `gemma4-31b` *Cross-Model Validation*).

## Isi Folder
- `Dataset_KG_Quran_6236.json` — Seluruh 114 surah / 6.236 ayat dalam format JSON array (skema selaras dengan `quran_ayat_kauniyah_50_final.json`).
- `Dataset_KG_Quran_6236.jsonl` — Format JSON Lines (1 ayat per baris) untuk pemrosesan streaming/chunking dan ekstraksi batch DeepTalk API.
- `dataset_summary.json` — Ringkasan verifikasi kelengkapan (total surah, total ayat, ukuran file, dan rincian per surah).
- `fetch_kemenag_6236.mjs` — Skrip pengunduh resmi API Kemenag RI (dengan retry otomatis dan verifikasi jumlah ayat per surah).
- `verify_dataset.mjs` — Skrip audit kualitas & kelengkapan 6.236 ayat.

## Skema Setiap Record Ayat
```json
{
  "surah_number": 1,
  "ayah_number": 1,
  "surah_name": "Al-Fatihah",
  "juz": 1,
  "page": 1,
  "location": "Makkiyah",
  "topic": "Umum",
  "arab": "...",
  "transliteration": "...",
  "translation": "...",
  "tafsir_ringkas": "...",
  "tafsir_tahlili": "...",
  "source": "Qur'an Kementerian Agama RI (https://quran.kemenag.go.id/)"
}
```
