import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_JSON = path.join(__dirname, "Dataset_KG_Quran_6236.json");
const OUT_JSONL = path.join(__dirname, "Dataset_KG_Quran_6236.jsonl");
const OUT_SUMMARY = path.join(__dirname, "dataset_summary.json");
const REF_KAUNIYAH = path.resolve(
  __dirname,
  "../folder_Farisah/capstone-tafsir 3/capstone-tafsir/backend/data/quran_ayat_kauniyah_50_final.json"
);

const HEADERS = {
  Origin: "https://quran.kemenag.go.id",
  Referer: "https://quran.kemenag.go.id/",
  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
  Accept: "application/json",
};

function cleanText(raw) {
  if (!raw || typeof raw !== "string") return "";
  return raw
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/p>\s*<p[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/\r\n/g, "\n")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

async function fetchJsonWithRetry(url, retries = 5) {
  let lastErr;
  for (let attempt = 1; attempt <= retries; attempt++) {
    try {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 30000);
      const res = await fetch(url, { headers: HEADERS, signal: controller.signal });
      clearTimeout(timeout);
      if (!res.ok) {
        throw new Error(`HTTP ${res.status} on ${url}`);
      }
      return await res.json();
    } catch (err) {
      lastErr = err;
      const delay = attempt * 1500;
      console.warn(`[Retry ${attempt}/${retries}] ${url} -> ${err.message} (wait ${delay}ms)`);
      await new Promise((r) => setTimeout(r, delay));
    }
  }
  throw lastErr;
}

async function main() {
  const t0 = Date.now();

  // Optional: preserve existing curated topics for the 50 kauniyah verses
  const topicMap = new Map();
  if (fs.existsSync(REF_KAUNIYAH)) {
    try {
      const refData = JSON.parse(fs.readFileSync(REF_KAUNIYAH, "utf-8"));
      for (const item of refData) {
        if (item.surah_number && item.ayah_number && item.topic) {
          topicMap.set(`${item.surah_number}:${item.ayah_number}`, String(item.topic).trim());
        }
      }
      console.log(`[Init] Loaded ${topicMap.size} existing kauniyah topic tags from reference file.`);
    } catch {}
  }

  console.log("[1/3] Fetching official 114 surah metadata from web-api.qurankemenag.net...");
  const surahRes = await fetchJsonWithRetry(
    "https://web-api.qurankemenag.net/quran-surah?start=0&limit=114"
  );
  const surahs = Array.isArray(surahRes?.data) ? surahRes.data : [];
  if (surahs.length !== 114) {
    throw new Error(`Expected 114 surahs, got ${surahs.length}`);
  }
  const expectedTotal = surahs.reduce((acc, s) => acc + Number(s.num_ayah || 0), 0);
  console.log(`[1/3] Verified 114 surahs, expected total verses = ${expectedTotal}.`);

  console.log("[2/3] Fetching all 114 surahs (ayah + Tafsir Ringkas/Wajiz + Tafsir Tahlili)...");
  const perSurahResults = new Array(114);
  const CONCURRENCY = 4;
  let nextIdx = 0;
  let doneSurahs = 0;

  async function worker() {
    while (true) {
      const idx = nextIdx++;
      if (idx >= surahs.length) break;
      const s = surahs[idx];
      const surahId = Number(s.id);
      const expectedCount = Number(s.num_ayah);

      // Fetch with safe limit slightly above expectedCount (max surah Al-Baqarah = 286)
      const url = `https://web-api.qurankemenag.net/quran-tafsir?surah=${surahId}&start=0&limit=${Math.max(
        300,
        expectedCount + 10
      )}`;
      const json = await fetchJsonWithRetry(url);
      let rows = Array.isArray(json?.data) ? json.data : [];

      // Safety fallback if API ever paginates smaller than expectedCount
      if (rows.length < expectedCount) {
        const collected = [...rows];
        while (collected.length < expectedCount) {
          const nextUrl = `https://web-api.qurankemenag.net/quran-tafsir?surah=${surahId}&start=${collected.length}&limit=${
            expectedCount - collected.length + 10
          }`;
          const nextJson = await fetchJsonWithRetry(nextUrl);
          const chunk = Array.isArray(nextJson?.data) ? nextJson.data : [];
          if (chunk.length === 0) break;
          collected.push(...chunk);
        }
        rows = collected;
      }

      if (rows.length !== expectedCount) {
        throw new Error(
          `Surah ${surahId} (${s.transliteration}) mismatch: expected ${expectedCount}, got ${rows.length}`
        );
      }

      rows.sort((a, b) => Number(a.ayah) - Number(b.ayah));
      const surahName = String(s.transliteration || s.latin || `Surah ${surahId}`).trim();
      const location = String(s.location || "").trim();

      perSurahResults[idx] = rows.map((r) => {
        const ayahNum = Number(r.ayah);
        const ref = `${surahId}:${ayahNum}`;
        return {
          surah_number: surahId,
          ayah_number: ayahNum,
          surah_name: surahName,
          juz: Number(r.juz || 0),
          page: Number(r.page || 0),
          location,
          topic: topicMap.get(ref) || "Umum",
          arab: cleanText(r.arabic || ""),
          transliteration: cleanText(r.latin || ""),
          translation: cleanText(r.translation || ""),
          tafsir_ringkas: cleanText(r.tafsir?.wajiz || ""),
          tafsir_tahlili: cleanText(r.tafsir?.tahlili || ""),
          source: "Qur'an Kementerian Agama RI (https://quran.kemenag.go.id/)",
        };
      });

      doneSurahs++;
      if (doneSurahs % 15 === 0 || doneSurahs === 114) {
        console.log(`[2/3] Progress: ${doneSurahs}/114 surah selesai...`);
      }
    }
  }

  await Promise.all(Array.from({ length: CONCURRENCY }, () => worker()));

  const allRecords = perSurahResults.flat();
  if (allRecords.length !== expectedTotal) {
    throw new Error(`Total records mismatch: expected ${expectedTotal}, got ${allRecords.length}`);
  }

  // Quality & completeness statistics
  let missingArab = 0;
  let missingTrans = 0;
  let missingRingkas = 0;
  let missingTahlili = 0;
  const surahBreakdown = [];

  for (let i = 0; i < surahs.length; i++) {
    const recs = perSurahResults[i];
    surahBreakdown.push({
      surah_number: Number(surahs[i].id),
      surah_name: String(surahs[i].transliteration || surahs[i].latin).trim(),
      location: String(surahs[i].location || "").trim(),
      ayah_count: recs.length,
    });
    for (const r of recs) {
      if (!r.arab) missingArab++;
      if (!r.translation) missingTrans++;
      if (!r.tafsir_ringkas) missingRingkas++;
      if (!r.tafsir_tahlili) missingTahlili++;
    }
  }

  console.log("[3/3] Writing JSON, JSONL, and summary files...");
  fs.writeFileSync(OUT_JSON, JSON.stringify(allRecords, null, 2), "utf-8");

  const jsonlStream = fs.createWriteStream(OUT_JSONL, { encoding: "utf-8" });
  for (const rec of allRecords) {
    jsonlStream.write(`${JSON.stringify(rec)}\n`);
  }
  await new Promise((resolve, reject) => {
    jsonlStream.end();
    jsonlStream.on("finish", resolve);
    jsonlStream.on("error", reject);
  });

  const jsonMb = (fs.statSync(OUT_JSON).size / (1024 * 1024)).toFixed(2);
  const jsonlMb = (fs.statSync(OUT_JSONL).size / (1024 * 1024)).toFixed(2);
  const elapsedSec = ((Date.now() - t0) / 1000).toFixed(1);

  const summary = {
    created_at: new Date().toISOString(),
    source: "Qur'an Kementerian Agama RI (https://quran.kemenag.go.id/)",
    api_endpoint: "https://web-api.qurankemenag.net/quran-tafsir",
    total_surah: surahs.length,
    total_ayah: allRecords.length,
    completeness: {
      missing_arab: missingArab,
      missing_translation: missingTrans,
      missing_tafsir_ringkas: missingRingkas,
      missing_tafsir_tahlili: missingTahlili,
    },
    files: {
      json: { path: OUT_JSON, size_mb: Number(jsonMb) },
      jsonl: { path: OUT_JSONL, size_mb: Number(jsonlMb) },
    },
    elapsed_seconds: Number(elapsedSec),
    surah_breakdown: surahBreakdown,
  };
  fs.writeFileSync(OUT_SUMMARY, JSON.stringify(summary, null, 2), "utf-8");

  console.log(`\nDONE in ${elapsedSec}s!`);
  console.log(`- Total Surah : ${summary.total_surah}`);
  console.log(`- Total Ayat  : ${summary.total_ayah}`);
  console.log(`- Missing     : arab=${missingArab}, trans=${missingTrans}, ringkas=${missingRingkas}, tahlili=${missingTahlili}`);
  console.log(`- JSON        : ${OUT_JSON} (${jsonMb} MB)`);
  console.log(`- JSONL       : ${OUT_JSONL} (${jsonlMb} MB)`);
}

main().catch((err) => {
  console.error("[FATAL]", err);
  process.exit(1);
});
