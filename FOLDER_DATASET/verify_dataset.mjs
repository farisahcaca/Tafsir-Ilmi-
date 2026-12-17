import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const JSON_PATH = path.join(__dirname, "Dataset_KG_Quran_6236.json");
const JSONL_PATH = path.join(__dirname, "Dataset_KG_Quran_6236.jsonl");

const REQUIRED_KEYS = [
  "surah_number",
  "ayah_number",
  "surah_name",
  "juz",
  "page",
  "location",
  "topic",
  "arab",
  "transliteration",
  "translation",
  "tafsir_ringkas",
  "tafsir_tahlili",
  "source",
];

const data = JSON.parse(fs.readFileSync(JSON_PATH, "utf-8"));
if (!Array.isArray(data)) throw new Error("Root JSON must be an array");

const surahSet = new Set();
const refSet = new Set();
let duplicates = 0;
let missingFields = 0;
let emptyArab = 0;
let emptyTrans = 0;
let emptyRingkas = 0;
let emptyTahlili = 0;
let htmlLeftover = 0;
const emptyTahliliRefs = [];
const emptyRingkasRefs = [];

for (const item of data) {
  surahSet.add(item.surah_number);
  const ref = `${item.surah_number}:${item.ayah_number}`;
  if (refSet.has(ref)) duplicates++;
  refSet.add(ref);

  for (const k of REQUIRED_KEYS) {
    if (!(k in item)) missingFields++;
  }
  if (!item.arab?.trim()) emptyArab++;
  if (!item.translation?.trim()) emptyTrans++;
  if (!item.tafsir_ringkas?.trim()) {
    emptyRingkas++;
    emptyRingkasRefs.push(ref);
  }
  if (!item.tafsir_tahlili?.trim()) {
    emptyTahlili++;
    emptyTahliliRefs.push(ref);
  }
  if (/<[a-z][\s\S]*>/i.test(item.tafsir_tahlili || "") || /<[a-z][\s\S]*>/i.test(item.tafsir_ringkas || "")) {
    htmlLeftover++;
  }
}

const jsonlLines = fs.readFileSync(JSONL_PATH, "utf-8").trim().split(/\r?\n/).length;

console.log("=== VERIFIKASI DATASET_KG_QURAN_6236 ===");
console.log("Total Surah unik :", surahSet.size);
console.log("Total Ayat (JSON):", data.length);
console.log("Total Baris JSONL:", jsonlLines);
console.log("Duplikat ref     :", duplicates);
console.log("Missing keys     :", missingFields);
console.log("Kosong arab      :", emptyArab);
console.log("Kosong terjemahan:", emptyTrans);
console.log("Kosong ringkas   :", emptyRingkas, emptyRingkasRefs.slice(0, 10));
console.log("Kosong tahlili   :", emptyTahlili, emptyTahliliRefs.slice(0, 10));
console.log("Sisa tag HTML    :", htmlLeftover);
console.log("\nSampel Ayat Pertama (1:1):");
console.log({
  surah_number: data[0].surah_number,
  ayah_number: data[0].ayah_number,
  surah_name: data[0].surah_name,
  juz: data[0].juz,
  location: data[0].location,
  topic: data[0].topic,
  arab: data[0].arab,
  translation: data[0].translation,
  tafsir_ringkas_preview: data[0].tafsir_ringkas.slice(0, 120) + "...",
  tafsir_tahlili_preview: data[0].tafsir_tahlili.slice(0, 120) + "...",
});
console.log("\nSampel Ayat Terakhir (114:6):");
const last = data[data.length - 1];
console.log({
  surah_number: last.surah_number,
  ayah_number: last.ayah_number,
  surah_name: last.surah_name,
  juz: last.juz,
  location: last.location,
  topic: last.topic,
  arab: last.arab,
  translation: last.translation,
  tafsir_ringkas_preview: last.tafsir_ringkas.slice(0, 120) + "...",
  tafsir_tahlili_preview: last.tafsir_tahlili.slice(0, 120) + "...",
});
