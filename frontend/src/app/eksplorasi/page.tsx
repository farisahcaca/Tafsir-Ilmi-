"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Search, Loader2, BookOpen, ArrowRight, Filter, Target } from "lucide-react";
import {
  fetchAyatList,
  fetchStats,
  ayatHref,
  formatAyahLabel,
  type AyatSummary,
  type Neo4jStats,
} from "@/lib/api";
import { TOPIC_META, topicMeta } from "@/lib/topics";

function EksplorasiContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTopic = searchParams.get("topik") ?? "all";

  const [ayatList, setAyatList] = useState<AyatSummary[]>([]);
  const [stats, setStats] = useState<Neo4jStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    setLoading(true);
    Promise.all([fetchAyatList(), fetchStats().catch(() => null)])
      .then(([list, st]) => {
        setAyatList(list);
        setStats(st);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Gagal memuat data dari API Neo4j.");
        setLoading(false);
      });
  }, []);

  const topicCounts = useMemo(() => {
    const m = new Map<string, number>();
    ayatList.forEach((a) => {
      const list = a.topics_list?.length ? a.topics_list : [a.topic].filter(Boolean);
      list.forEach((t) => m.set(t, (m.get(t) || 0) + 1));
    });
    return m;
  }, [ayatList]);

  const topicNames = useMemo(() => {
    const known = Object.keys(TOPIC_META).filter((t) => topicCounts.has(t));
    const others = [...topicCounts.keys()]
      .filter((t) => !known.includes(t))
      .sort((a, b) => (topicCounts.get(b) || 0) - (topicCounts.get(a) || 0));
    return [...known, ...others];
  }, [topicCounts]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ayatList.filter((a) => {
      const topics = a.topics_list?.length ? a.topics_list : [a.topic];
      if (activeTopic !== "all" && !topics.some((t) => t.toLowerCase() === activeTopic.toLowerCase())) {
        return false;
      }
      if (!q) return true;
      const hay = `${a.surah_name} ${a.ref} ${a.translation ?? ""} ${a.main_object ?? ""} ${topics.join(" ")}`.toLowerCase();
      return hay.includes(q) || a.ref === q;
    });
  }, [ayatList, activeTopic, query]);

  const setTopic = (t: string) => {
    router.replace(t === "all" ? "/eksplorasi" : `/eksplorasi?topik=${encodeURIComponent(t)}`, {
      scroll: false,
    });
  };

  const chip = (active: boolean) =>
    `px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-all cursor-pointer flex items-center gap-1.5 ${
      active
        ? "bg-emerald-600 text-white border-emerald-600 shadow-xs dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40"
        : "bg-white text-slate-700 border-slate-200 hover:border-emerald-300 hover:bg-emerald-50/50 dark:bg-transparent dark:text-gray-400 dark:border-white/10 dark:hover:border-white/20"
    }`;

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-gray-950 px-6 py-12 transition-colors duration-200">
      <div className="max-w-6xl mx-auto">
        <div className="mb-6">
          <h1 className="text-3xl font-extrabold text-slate-900 dark:text-white mb-2 tracking-tight">
            Eksplorasi Tafsir &amp; Ayat
          </h1>
          <p className="text-slate-600 dark:text-gray-400">
            Jelajahi studi kasus ayat kauniyah beserta Tafsir Ringkas &amp; Tafsir Tahlili asli Kemenag RI
            yang terintegrasi dalam satu Knowledge Graph terpadu.
          </p>

          {/* Ringkasan korpus minimalis */}
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs font-medium text-slate-500 dark:text-gray-400">
            <span className="inline-flex items-center gap-1.5 text-slate-700 dark:text-gray-200">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              <strong className="font-semibold">
                {ayatList.reduce((acc, a) => acc + (a.ayah_end && a.ayah_end > a.ayah_number ? a.ayah_end - a.ayah_number + 1 : 1), 0) || ayatList.length} Ayat
              </strong>
              <span className="text-slate-400 dark:text-gray-500">({ayatList.length} unit tafsir)</span>
            </span>
            <span className="text-slate-300 dark:text-gray-700">•</span>
            <span>
              <strong className="font-semibold text-slate-700 dark:text-gray-200">{topicCounts.size}</strong> Topik Tematik
            </span>
            <span className="text-slate-300 dark:text-gray-700">•</span>
            <span>
              <strong className="font-semibold text-slate-700 dark:text-gray-200">{stats?.shared_concepts ?? "—"}</strong> Konsep Penghubung
            </span>
            <span className="text-slate-300 dark:text-gray-700">•</span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/70 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/20">
              Sumber: Kemenag RI
            </span>
          </div>
        </div>

        {/* Pencarian */}
        <div className="relative mb-4">
          <Search size={16} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Cari nama surah, nomor ayat (mis. 51:47), kata kunci terjemahan, topik, atau konsep utama..."
            className="w-full pl-11 pr-4 py-3 rounded-xl bg-white border border-slate-300 text-slate-800 text-sm focus:outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 dark:bg-white/5 dark:border-white/10 dark:text-white dark:placeholder:text-gray-500"
          />
        </div>

        {/* Filter topik dinamis dari Neo4j */}
        <div className="flex items-center gap-2 mb-6 flex-wrap">
          <Filter size={15} className="text-slate-500 dark:text-gray-400" />
          <button onClick={() => setTopic("all")} className={chip(activeTopic === "all")}>
            Semua <span className="opacity-70">({ayatList.length})</span>
          </button>
          {topicNames.map((t) => {
            const Icon = topicMeta(t).icon;
            return (
              <button key={t} onClick={() => setTopic(t)} className={chip(activeTopic === t)}>
                <Icon size={13} /> {t} <span className="opacity-70">({topicCounts.get(t)})</span>
              </button>
            );
          })}
        </div>

        {activeTopic !== "all" && (
          <div className="mb-6 p-4 rounded-xl bg-white border border-slate-200/80 text-sm text-slate-700 dark:bg-white/3 dark:border-white/8 dark:text-gray-300">
            <strong className="text-slate-900 dark:text-white">{activeTopic}:</strong>{" "}
            {topicMeta(activeTopic).desc}
          </div>
        )}

        {/* Daftar ayat */}
        {loading ? (
          <div className="flex items-center justify-center py-20 text-slate-500 dark:text-gray-500 font-medium gap-2">
            <Loader2 size={16} className="animate-spin" /> Memuat data dari Neo4j...
          </div>
        ) : error ? (
          <div className="p-5 rounded-xl bg-red-50 border border-red-200 text-red-800 text-sm dark:bg-red-500/10 dark:border-red-500/30 dark:text-red-300">
            Gagal terhubung ke API FastAPI/Neo4j: {error}. Pastikan backend FastAPI berjalan di{" "}
            <code className="font-mono">http://localhost:8000</code> dan instance Neo4j Desktop aktif.
          </div>
        ) : filtered.length === 0 ? (
          <div className="py-20 text-center text-slate-500 dark:text-gray-400">
            {ayatList.length === 0
              ? "Belum ada data ayat di Neo4j. Jalankan python import_dataset.py di folder backend."
              : "Tidak ada ayat yang cocok dengan pencarian."}
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {filtered.map((a) => {
              const topics = a.topics_list?.length ? a.topics_list : [a.topic].filter(Boolean);
              return (
                <Link
                  key={a.id}
                  href={ayatHref(a)}
                  className="flex flex-col p-5 rounded-xl bg-white border border-slate-200/80 hover:border-emerald-400 hover:shadow-md transition-all group dark:bg-white/3 dark:border-white/8 dark:hover:border-emerald-500/50 dark:hover:bg-white/5"
                >
                  <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
                    <span className="font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                      <BookOpen size={15} className="text-emerald-600 dark:text-emerald-400" />
                      {formatAyahLabel(a)}
                      <span className="text-xs font-medium text-slate-400">({a.ref})</span>
                    </span>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {topics.map((tName) => {
                        const meta = topicMeta(tName);
                        const Icon = meta.icon;
                        return (
                          <span
                            key={tName}
                            className={`text-xs px-2.5 py-0.5 rounded-full border font-bold flex items-center gap-1 ${meta.badge}`}
                          >
                            <Icon size={12} /> {tName}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                  {a.arab && (
                    <p
                      dir="rtl"
                      className="text-xl leading-loose text-slate-900 dark:text-white font-serif line-clamp-2 mb-2"
                    >
                      {a.arab}
                    </p>
                  )}
                  <p className="text-sm text-slate-600 dark:text-gray-400 line-clamp-3 leading-relaxed flex-1">
                    {a.translation}
                  </p>
                  <div className="flex items-center justify-between gap-2 mt-4">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {a.main_object && (
                        <span className="text-[11px] px-2 py-0.5 rounded-md bg-amber-50 text-amber-800 border border-amber-200 font-semibold flex items-center gap-1 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30">
                          <Target size={11} /> {a.main_object}
                        </span>
                      )}
                    </div>
                    <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-400 flex items-center gap-1 group-hover:gap-2 transition-all">
                      Rincian &amp; Graph <ArrowRight size={13} />
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

export default function EksplorasiPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center min-h-screen text-slate-500 gap-2">
          <Loader2 className="animate-spin" size={16} /> Memuat...
        </div>
      }
    >
      <EksplorasiContent />
    </Suspense>
  );
}
