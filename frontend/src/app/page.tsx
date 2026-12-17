"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  Brain,
  Network,
  ArrowRight,
  Sparkles,
  Compass,
  GitBranch,
} from "lucide-react";
import { fetchStats, type Neo4jStats } from "@/lib/api";

export default function HomePage() {
  const [stats, setStats] = useState<Neo4jStats | null>(null);

  useEffect(() => {
    fetchStats()
      .then((s) => setStats(s))
      .catch(() => setStats(null));
  }, []);

  const totalVerses = stats?.total_verses ?? 50;
  const totalTopics = stats?.total_topics ?? 7;
  const totalConcepts = stats?.total_concepts ?? 0;
  const sharedConcepts = stats?.shared_concepts ?? 0;

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-gray-950 transition-colors duration-200">
      {/* Hero Section */}
      <section className="relative overflow-hidden px-6 pt-24 pb-28">
        <div className="absolute inset-0 -z-10 pointer-events-none">
          <div className="absolute top-1/4 left-1/2 -translate-x-1/2 w-[600px] h-[400px] bg-emerald-400/15 dark:bg-emerald-500/10 rounded-full blur-3xl" />
          <div className="absolute top-1/3 left-1/4 w-[350px] h-[350px] bg-teal-400/10 dark:bg-teal-500/8 rounded-full blur-3xl" />
        </div>

        <div className="max-w-4xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/20 text-emerald-800 dark:text-emerald-400 text-sm font-semibold mb-8 shadow-xs">
            <Sparkles size={14} className="text-emerald-600 dark:text-emerald-400" />
            Neo4j Knowledge Graph · Tafsir Tahlili Kemenag RI · Read-Before-Write LLM
          </div>

          <h1 className="text-5xl md:text-6xl font-extrabold text-slate-900 dark:text-white leading-tight mb-6 tracking-tight">
            Knowledge Graph Terpadu
            <br />
            <span className="bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-700 dark:from-emerald-400 dark:to-teal-400 bg-clip-text text-transparent">
              Tafsir Al-Qur&apos;an Kemenag RI
            </span>
          </h1>

          <p className="text-lg text-slate-600 dark:text-gray-400 max-w-2xl mx-auto mb-10 leading-relaxed font-normal">
            Konstruksi otomatis{" "}
            <strong className="text-emerald-700 dark:text-emerald-400 font-semibold">
              satu Knowledge Graph terpadu di Neo4j
            </strong>{" "}
            secara umum (<em>domain-agnostic</em>) langsung dari{" "}
            <strong className="text-slate-900 dark:text-white font-semibold">
              Tafsir Tahlili asli Kemenag RI
            </strong>{" "}
            dengan mekanisme <em>Read-Before-Write</em> — dengan studi kasus 50 ayat kauniyah.
          </p>

          <div className="flex items-center justify-center gap-4 flex-wrap">
            <Link
              href="/eksplorasi"
              className="flex items-center gap-2 px-6 py-3.5 bg-emerald-600 hover:bg-emerald-500 text-white font-bold rounded-xl transition-all shadow-lg shadow-emerald-600/25 hover:scale-[1.02] dark:bg-emerald-500 dark:hover:bg-emerald-400 dark:text-gray-950"
            >
              <Compass size={16} /> Jelajahi Ayat <ArrowRight size={16} />
            </Link>
            <Link
              href="/visualisasi"
              className="flex items-center gap-2 px-6 py-3.5 bg-white hover:bg-slate-100 text-slate-800 border border-slate-200 shadow-xs font-semibold rounded-xl transition-all hover:scale-[1.02] dark:bg-white/5 dark:hover:bg-white/10 dark:text-white dark:border-white/10 dark:shadow-none"
            >
              <Network size={16} /> Peta Global Neo4j
            </Link>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="px-6 pb-20">
        <div className="max-w-5xl mx-auto grid md:grid-cols-3 gap-6">
          {[
            {
              icon: BookOpen,
              title: "100% Tafsir Asli Kemenag RI",
              desc: "Ekstraksi Knowledge Graph dilakukan langsung dari teks Tafsir Tahlili Kemenag RI tanpa ringkasan AI perantara, dilengkapi Tafsir Ringkas resmi di halaman detail.",
            },
            {
              icon: Brain,
              title: "Umum & Relasi Dinamis",
              desc: "Metode prompting bersifat umum (berlaku untuk ayat sains, hukum waris, keluarga, akhlak, dll.) dengan struktur graf bercabang dan relasi semantik dinamis.",
            },
            {
              icon: GitBranch,
              title: "1 Graf Terpadu (Read-Before-Write)",
              desc: "Sebelum mengekstrak ayat baru, sistem membaca node Neo4j eksisting agar konsep & topik yang sama langsung menyatu melalui MERGE tanpa duplikasi.",
            },
          ].map(({ icon: Icon, title, desc }) => (
            <div
              key={title}
              className="p-6 rounded-2xl bg-white border border-slate-200/80 hover:border-emerald-400 shadow-xs hover:shadow-md transition-all group hover:-translate-y-1 dark:bg-white/3 dark:border-white/8 dark:hover:border-emerald-500/30 dark:shadow-none"
            >
              <div className="w-11 h-11 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-100 dark:border-emerald-500/20 flex items-center justify-center mb-4 text-emerald-700 dark:text-emerald-400 transition-colors group-hover:bg-emerald-600 group-hover:text-white">
                <Icon size={20} />
              </div>
              <h3 className="font-bold text-slate-900 dark:text-white mb-2 text-base">{title}</h3>
              <p className="text-sm text-slate-600 dark:text-gray-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Live Neo4j Stats */}
      <section className="px-6 pb-24">
        <div className="max-w-4xl mx-auto">
          <div className="p-8 rounded-2xl bg-gradient-to-br from-emerald-50 via-teal-50/50 to-white border border-emerald-200/80 shadow-sm dark:bg-gradient-to-br dark:from-emerald-950/50 dark:to-teal-950/30 dark:border-emerald-800/30 dark:shadow-none">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-6 text-center">
              {[
                { value: String(totalVerses), label: "Ayat di Neo4j" },
                { value: String(totalTopics), label: "Topik Dinamis" },
                { value: totalConcepts ? String(totalConcepts) : "—", label: "Konsep Unik" },
                { value: sharedConcepts ? String(sharedConcepts) : "—", label: "Konsep Penghubung" },
              ].map(({ value, label }) => (
                <div key={label}>
                  <div className="text-3xl font-extrabold text-emerald-700 dark:text-emerald-400 mb-1">
                    {value}
                  </div>
                  <div className="text-sm text-slate-600 dark:text-gray-400 font-medium">{label}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
