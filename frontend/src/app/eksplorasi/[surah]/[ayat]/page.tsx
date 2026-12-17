"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Loader2,
  Target,
  Network,
  ScrollText,
  BookMarked,
  Languages,
  GitBranch,
} from "lucide-react";
import {
  fetchAyatDetail,
  fetchAyatList,
  ayatHref,
  formatAyahLabel,
  type AyatDetail,
  type AyatSummary,
} from "@/lib/api";
import { topicMeta } from "@/lib/topics";
import AyatKnowledgeGraph from "@/components/AyatKnowledgeGraph";

const TABS = [
  { key: "ringkas", label: "Tafsir Ringkas (Kemenag RI)", icon: ScrollText },
  { key: "tahlili", label: "Tafsir Tahlili (Kemenag RI)", icon: BookMarked },
] as const;

function DetailContent() {
  const params = useParams<{ surah: string; ayat: string }>();
  const surah = Number(params.surah);
  const ayatNo = Number(params.ayat);

  const [ayat, setAyat] = useState<AyatDetail | null>(null);
  const [allRefs, setAllRefs] = useState<AyatSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("ringkas");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    setTab("ringkas");
    Promise.all([
      fetchAyatDetail(surah, ayatNo),
      fetchAyatList().catch(() => [] as AyatSummary[]),
    ])
      .then(([detail, list]) => {
        if (cancelled) return;
        setAyat(detail);
        setAllRefs(list);
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Ayat tidak ditemukan di Neo4j.");
        setAyat(null);
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [surah, ayatNo]);

  const { prev, next } = useMemo(() => {
    const idx = allRefs.findIndex(
      (r) => r.surah_number === surah && r.ayah_number === ayatNo
    );
    return {
      prev: idx > 0 ? allRefs[idx - 1] : null,
      next: idx >= 0 && idx < allRefs.length - 1 ? allRefs[idx + 1] : null,
    };
  }, [allRefs, surah, ayatNo]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] text-slate-500 dark:text-gray-500 gap-2">
        <Loader2 size={16} className="animate-spin" /> Memuat rincian ayat dari Neo4j...
      </div>
    );
  }

  if (!ayat) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-20 text-center">
        <p className="text-lg font-semibold text-slate-800 dark:text-white mb-2">
          Ayat QS. {surah}:{ayatNo} tidak ditemukan
        </p>
        <p className="text-sm text-slate-500 dark:text-gray-400 mb-6">
          {error || "Ayat ini belum tersedia dalam database Neo4j."}
        </p>
        <Link href="/eksplorasi" className="text-emerald-700 dark:text-emerald-400 font-semibold">
          ← Kembali ke Eksplorasi
        </Link>
      </div>
    );
  }

  const tafsirText = tab === "ringkas" ? ayat.tafsir_ringkas : ayat.tafsir_tahlili;
  const card =
    "p-6 rounded-2xl bg-white border border-slate-200/90 shadow-xs dark:bg-white/3 dark:border-white/8 dark:shadow-none";

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-gray-950 px-6 py-10 transition-colors duration-200">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Breadcrumb */}
        <div className="flex items-center justify-between gap-3 flex-wrap text-sm">
          <Link
            href="/eksplorasi"
            className="flex items-center gap-1.5 text-slate-600 hover:text-emerald-700 dark:text-gray-400 dark:hover:text-emerald-400 font-medium"
          >
            <ArrowLeft size={15} /> Eksplorasi Ayat
          </Link>
          <div className="flex items-center gap-2">
            {prev && (
              <Link
                href={ayatHref(prev)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 hover:border-emerald-400 text-xs font-semibold flex items-center gap-1 dark:bg-white/5 dark:border-white/10 dark:text-gray-300"
              >
                <ArrowLeft size={13} /> {formatAyahLabel(prev)}
              </Link>
            )}
            {next && (
              <Link
                href={ayatHref(next)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 hover:border-emerald-400 text-xs font-semibold flex items-center gap-1 dark:bg-white/5 dark:border-white/10 dark:text-gray-300"
              >
                {formatAyahLabel(next)} <ArrowRight size={13} />
              </Link>
            )}
          </div>
        </div>

        {/* Header */}
        <div>
          <div className="flex items-center gap-2 flex-wrap mb-2">
            {(ayat.topics_list?.length ? ayat.topics_list : [ayat.topics]).map((tp) => {
              if (!tp?.name) return null;
              const m = topicMeta(tp.name);
              const Icon = m.icon;
              return (
                <Link
                  key={tp.name}
                  href={`/eksplorasi?topik=${encodeURIComponent(tp.name)}`}
                  className={`text-xs px-2.5 py-0.5 rounded-full border font-bold flex items-center gap-1 ${m.badge}`}
                >
                  <Icon size={12} /> {tp.name}
                </Link>
              );
            })}
            {ayat.main_object && (
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-bold flex items-center gap-1 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30">
                <Target size={12} /> Objek Utama: {ayat.main_object}
              </span>
            )}
          </div>
          <h1 className="text-3xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            {formatAyahLabel(ayat)}
          </h1>
          <p className="text-sm text-slate-500 dark:text-gray-400 mt-1">
            Surah ke-{ayat.surah_number}, ayat{" "}
            {ayat.ayah_end && ayat.ayah_end > ayat.ayah_number
              ? `ke-${ayat.ayah_number} sampai ${ayat.ayah_end} (Tafsir Multi-Ayat)`
              : `ke-${ayat.ayah_number}`}
          </p>
        </div>

        {/* Rincian Ayat (mendukung single-ayat dan multi-ayat range) */}
        <div className={card}>
          <h2 className="text-lg font-bold text-emerald-700 dark:text-emerald-400 mb-4 flex items-center gap-2">
            <BookOpen size={18} /> Rincian Ayat Al-Qur&apos;an
          </h2>

          {ayat.verses_range && ayat.verses_range.length > 1 ? (
            <div className="space-y-4">
              {ayat.verses_range.map((v) => (
                <div
                  key={v.ayah_number}
                  className="p-4 rounded-xl bg-amber-50/40 border border-amber-200/60 dark:bg-gray-950 dark:border-white/5"
                >
                  <span className="text-xs font-bold text-emerald-700 dark:text-emerald-400">
                    Ayat {v.ayah_number}
                  </span>
                  <p dir="rtl" className="text-2xl leading-[2.3] text-slate-900 dark:text-white text-right font-serif my-2">
                    {v.arab}
                  </p>
                  {v.transliteration && (
                    <p className="text-xs italic text-slate-600 dark:text-gray-400 mb-1">
                      {v.transliteration}
                    </p>
                  )}
                  <p className="text-sm text-slate-800 dark:text-gray-200">{v.translation}</p>
                </div>
              ))}
            </div>
          ) : (
            <>
              <div className="p-5 rounded-xl bg-amber-50/40 border border-amber-200/60 mb-4 dark:bg-gray-950 dark:border-white/5">
                <p
                  dir="rtl"
                  className="text-3xl leading-[2.4] text-slate-900 dark:text-white text-right font-serif"
                >
                  {ayat.arab}
                </p>
              </div>
              {ayat.transliteration && (
                <div className="mb-4">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-gray-400 mb-1 flex items-center gap-1">
                    <Languages size={12} /> Transliterasi
                  </p>
                  <p className="text-sm italic text-slate-700 dark:text-gray-300 leading-relaxed">
                    {ayat.transliteration}
                  </p>
                </div>
              )}
              <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200/80 dark:bg-emerald-950/20 dark:border-emerald-500/10">
                <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-800 dark:text-emerald-400 mb-1">
                  Terjemahan Resmi (Kemenag RI)
                </p>
                <p className="text-sm text-slate-800 dark:text-gray-200 leading-relaxed">
                  {ayat.translation}
                </p>
              </div>
            </>
          )}
        </div>

        {/* Tafsir Resmi Kemenag RI (Hanya Tafsir Ringkas & Tafsir Tahlili) */}
        <div className={card}>
          <div className="flex gap-2 flex-wrap mb-4">
            {TABS.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`px-3.5 py-2 rounded-lg text-xs font-bold flex items-center gap-1.5 border transition-all cursor-pointer ${
                  tab === key
                    ? "bg-emerald-600 text-white border-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40"
                    : "bg-white text-slate-600 border-slate-200 hover:border-emerald-300 dark:bg-transparent dark:text-gray-400 dark:border-white/10"
                }`}
              >
                <Icon size={14} /> {label}
              </button>
            ))}
          </div>
          <div className="max-h-[480px] overflow-y-auto pr-2">
            <p className="text-sm text-slate-800 dark:text-gray-300 leading-7 whitespace-pre-line">
              {tafsirText || "Teks tafsir resmi Kemenag RI tidak tersedia untuk tab ini."}
            </p>
          </div>
          <p className="mt-3 text-[11px] text-slate-500 dark:text-gray-500">
            Sumber resmi: Kementerian Agama Republik Indonesia. Knowledge Graph di bawah diekstrak
            langsung 100% dari teks <strong>Tafsir Tahlili Kemenag RI</strong> tanpa ringkasan AI perantara.
          </p>
        </div>

        {/* Knowledge Graph dari Neo4j */}
        <div className="space-y-3">
          <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Network size={18} className="text-emerald-600 dark:text-emerald-400" /> Knowledge Graph
            Ayat (Neo4j)
          </h2>
          <p className="text-sm text-slate-600 dark:text-gray-400">
            Subgraf dari Knowledge Graph terpadu di Neo4j dengan struktur bercabang dan relasi dinamis.
            Klik node untuk melihat penjelasan dari Tafsir Tahlili serta tautan ke ayat lain yang berbagi konsep sama.
          </p>
          <AyatKnowledgeGraph
            graphNodes={ayat.graph.nodes}
            graphEdges={ayat.graph.edges}
            topic={ayat.topics?.name}
            height={560}
          />
        </div>

        {/* Thematic Paths (untuk Evaluasi Cascading Error & GraphRAG) */}
        {ayat.thematic_paths && ayat.thematic_paths.length > 0 && (
          <div className={card}>
            <h2 className="text-base font-bold text-slate-900 dark:text-white mb-2 flex items-center gap-2">
              <GitBranch size={16} className="text-emerald-600 dark:text-emerald-400" /> Jalur Tematik
              (Thematic Paths dari Root Tafsir)
            </h2>
            <p className="text-xs text-slate-500 dark:text-gray-400 mb-3">
              Digunakan sebagai dasar evaluasi <em>Cascading Error</em> dan integrasi konteks <em>GraphRAG</em>.
            </p>
            <div className="space-y-2">
              {ayat.thematic_paths.map((p, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 font-mono text-xs text-slate-700 leading-relaxed dark:bg-white/5 dark:border-white/10 dark:text-gray-300"
                >
                  {p}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function AyatDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center min-h-screen text-slate-500 gap-2">
          <Loader2 className="animate-spin" size={16} /> Memuat...
        </div>
      }
    >
      <DetailContent />
    </Suspense>
  );
}
