-- =====================================================================
-- MIGRASI REVISI: Sistem Informasi Eksplorasi Ayat Kauniyah
-- Jalankan SEKALI di Supabase Dashboard -> SQL Editor (sebelum import_dataset.py)
-- Aman dijalankan berulang (IF NOT EXISTS).
-- =====================================================================

-- Kolom rincian ayat dari dataset quran_ayat_kauniyah.json
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS surah_number   INT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS ayah_number    INT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS surah_name     VARCHAR(100);
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS arab           TEXT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS transliteration TEXT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS translation    TEXT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS tafsir_ringkas TEXT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS tafsir_tahlili TEXT;
ALTER TABLE tafsir ADD COLUMN IF NOT EXISTS main_object    VARCHAR(255);

-- Kolom `content` kini berisi tafsir_text (Tafsir Ilmi / penjelasan sains fenomena alam)
COMMENT ON COLUMN tafsir.content IS 'Tafsir Ilmi: penjelasan fenomena alam (tafsir_text dari dataset)';

-- Satu baris per ayat
CREATE UNIQUE INDEX IF NOT EXISTS tafsir_surah_ayah_uniq ON tafsir (surah_number, ayah_number);

-- Pastikan kolom deskripsi node tersedia
ALTER TABLE nodes ADD COLUMN IF NOT EXISTS deskripsi TEXT;
