"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import ReactFlow, {
  Node,
  Edge,
  Background,
  Controls,
  MiniMap,
  BackgroundVariant,
  MarkerType,
  Position,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  GitFork,
  Loader2,
  Globe2,
  BookOpen,
  Sparkles,
  FlaskConical,
  Link2,
  CheckCircle2,
  Search,
} from "lucide-react";
import {
  fetchAyatList,
  fetchGlobalGraph,
  extractTafsirLive,
  type AyatSummary,
  type GlobalGraphResponse,
  type GraphNodeItem,
  type ExtractResponse,
} from "@/lib/api";
import { topicMeta } from "@/lib/topics";
import AyatKnowledgeGraph, { getDynamicEdgeColor } from "@/components/AyatKnowledgeGraph";

const SAMPLE_NON_SCIENCE = {
  surah_number: 4,
  ayah_number: 11,
  surah_name: "An-Nisa'",
  tafsir_tahlili:
    "Allah mensyariatkan dan mewajibkan kepadamu ketentuan pembagian harta warisan untuk anak-anakmu, yaitu bagian seorang anak laki-laki sama dengan bagian dua orang anak perempuan. Hal ini karena anak laki-laki memikul tanggung jawab nafkah keluarga dan mahar, sedangkan anak perempuan tidak dibebani kewajiban tersebut. Jika ahli waris hanya terdiri dari anak-anak perempuan lebih dari dua orang, maka bagian mereka adalah dua pertiga dari harta yang ditinggalkan; jika anak perempuan itu seorang saja, maka ia memperoleh separuh harta. Adapun untuk kedua orang tua (ibu dan bapak), masing-masing memperoleh seperenam dari harta warisan apabila yang meninggal mempunyai anak. Jika orang yang meninggal tidak mempunyai anak dan ia diwarisi oleh kedua ibu bapaknya saja, maka ibunya mendapat sepertiga. Pembagian warisan tersebut wajib dilaksanakan setelah dipenuhi wasiat yang dibuat oleh pewaris dan setelah dilunasi seluruh utang-utangnya.",
};

function parseRefToHref(ref: string): string | null {
  const m = ref.match(/^(\d+):(\d+)/);
  if (!m) return null;
  return `/eksplorasi/${m[1]}/${m[2]}`;
}

/**
 * OPSI 1 — Split-View Explorer Konsep Terpadu:
 * Kiri: Daftar Konsep Penghubung (diurutkan dari yang paling banyak menghubungkan ayat)
 * Kanan: Graf fokus bersih berpusat di konsep terpilih -> ayat-ayat yang terhubung + label relasi.
 */
function UnifiedNeo4jGlobalGraph({
  data,
}: {
  data: GlobalGraphResponse;
  topicFilter: string;
}) {
  const [searchConcept, setSearchConcept] = useState("");
  const [selectedConceptId, setSelectedConceptId] = useState<string | null>(null);
  const [selectedVerseNode, setSelectedVerseNode] = useState<GraphNodeItem | null>(null);

  const visibleVerseRefSet = useMemo(
    () => new Set(data.nodes.filter((n) => n.type === "Tafsir" && n.ref).map((n) => n.ref!)),
    [data]
  );

  const conceptList = useMemo(() => {
    const all = data.nodes
      .filter((n) => n.type === "Konsep" || n.type === "Objek Utama")
      .map((c) => {
        const localCount = (c.shared_verses || []).filter((r) => visibleVerseRefSet.has(r)).length;
        return { node: c, localCount: localCount || c.shared_verses?.length || 0 };
      })
      .sort((a, b) => b.localCount - a.localCount);
    const shared = all.filter((x) => x.localCount >= 2);
    return shared.length > 0 ? shared : all;
  }, [data, visibleVerseRefSet]);

  const filteredConcepts = useMemo(() => {
    const q = searchConcept.trim().toLowerCase();
    if (!q) return conceptList;
    return conceptList.filter((x) => x.node.label.toLowerCase().includes(q));
  }, [conceptList, searchConcept]);

  const activeEntry = useMemo(() => {
    if (!conceptList.length) return null;
    return conceptList.find((x) => x.node.id === selectedConceptId) ?? conceptList[0];
  }, [conceptList, selectedConceptId]);

  const activeConcept = activeEntry?.node ?? null;

  const { nodes, edges, connectedCount } = useMemo(() => {
    if (!activeConcept) return { nodes: [] as Node[], edges: [] as Edge[], connectedCount: 0 };

    const nodeMap = new Map(data.nodes.map((n) => [n.id, n]));
    const verseLinks = new Map<string, { verse: GraphNodeItem; relation: string; id: string }>();

    data.edges.forEach((e) => {
      if (e.target_node_id === activeConcept.id) {
        const src = nodeMap.get(e.source_node_id);
        if (src?.type === "Tafsir" && !verseLinks.has(src.id)) {
          verseLinks.set(src.id, { verse: src, relation: e.relation, id: e.id });
        }
      } else if (e.source_node_id === activeConcept.id) {
        const tgt = nodeMap.get(e.target_node_id);
        if (tgt?.type === "Tafsir" && !verseLinks.has(tgt.id)) {
          verseLinks.set(tgt.id, { verse: tgt, relation: e.relation, id: e.id });
        }
      }
    });

    (activeConcept.shared_verses || []).forEach((ref) => {
      const vNode = data.nodes.find((n) => n.type === "Tafsir" && n.ref === ref);
      if (vNode && !verseLinks.has(vNode.id)) {
        verseLinks.set(vNode.id, { verse: vNode, relation: ":MEMBAHAS", id: `ref-${vNode.id}` });
      }
    });

    const linkedList = [...verseLinks.values()].sort(
      (a, b) =>
        (a.verse.surah_number || 0) - (b.verse.surah_number || 0) ||
        (a.verse.ayah_number || 0) - (b.verse.ayah_number || 0)
    );

    const half = Math.ceil(linkedList.length / 2);
    const leftVerses = linkedList.slice(0, half);
    const rightVerses = linkedList.slice(half);

    const ROW_GAP = 86;
    const maxRows = Math.max(leftVerses.length, rightVerses.length, 1);
    const centerY = ((maxRows - 1) * ROW_GAP) / 2;

    const isMain = activeConcept.type === "Objek Utama";
    const rfNodes: Node[] = [
      {
        id: activeConcept.id,
        position: { x: 430, y: centerY },
        data: {
          label: `${isMain ? "OBJEK UTAMA" : "KONSEP"}\n${activeConcept.label}\n🔗 ${linkedList.length} ayat terhubung`,
          raw: activeConcept,
        },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        style: {
          background: isMain ? "#fef3c7" : "#d1fae5",
          color: isMain ? "#78350f" : "#064e3b",
          border: isMain ? "2.5px solid #f59e0b" : "2.5px solid #10b981",
          borderRadius: 16,
          fontSize: 13.5,
          fontWeight: 800,
          width: 225,
          padding: "14px 16px",
          whiteSpace: "pre-wrap",
          textAlign: "center",
          boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.12)",
        },
      },
    ];

    const rfEdges: Edge[] = [];

    const placeSide = (items: typeof linkedList, side: "left" | "right") => {
      const startY = centerY - ((items.length - 1) * ROW_GAP) / 2;
      items.forEach((item, idx) => {
        const x = side === "left" ? 0 : 880;
        const y = startY + idx * ROW_GAP;
        rfNodes.push({
          id: item.verse.id,
          position: { x, y },
          data: {
            label: item.verse.label.replace(/^Tafsir\s+/i, ""),
            raw: item.verse,
          },
          sourcePosition: side === "left" ? Position.Right : Position.Left,
          targetPosition: side === "left" ? Position.Right : Position.Left,
          style: {
            background: "#eff6ff",
            color: "#1e3a8a",
            border: "2px solid #93c5fd",
            borderRadius: 12,
            fontSize: 12.5,
            fontWeight: 700,
            width: 215,
            padding: "10px 12px",
            textAlign: "center",
            cursor: "pointer",
            boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
          },
        });

        const color = getDynamicEdgeColor(item.relation);
        rfEdges.push({
          id: item.id,
          source: side === "left" ? item.verse.id : activeConcept.id,
          target: side === "left" ? activeConcept.id : item.verse.id,
          type: "smoothstep",
          label: item.relation,
          labelStyle: { fontSize: 10.5, fontWeight: 700, fill: "#334155" },
          labelBgStyle: { fill: "#ffffff", fillOpacity: 0.96 },
          labelBgPadding: [6, 3],
          labelBgBorderRadius: 6,
          markerEnd:
            side === "left"
              ? { type: MarkerType.ArrowClosed, color, width: 15, height: 15 }
              : undefined,
          markerStart:
            side === "right"
              ? { type: MarkerType.ArrowClosed, color, width: 15, height: 15 }
              : undefined,
          style: { stroke: color, strokeWidth: 1.8 },
        });
      });
    };

    placeSide(leftVerses, "left");
    placeSide(rightVerses, "right");

    return { nodes: rfNodes, edges: rfEdges, connectedCount: linkedList.length };
  }, [activeConcept, data]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* Sidebar Kiri: Daftar Konsep Penghubung */}
      <div
        className="lg:col-span-4 xl:col-span-3 rounded-2xl bg-white border border-slate-200/90 shadow-xs flex flex-col overflow-hidden dark:bg-gray-900/60 dark:border-white/10"
        style={{ height: 640 }}
      >
        <div className="p-3.5 border-b border-slate-100 dark:border-white/10 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-gray-400">
              Konsep Penghubung ({filteredConcepts.length})
            </span>
          </div>
          <div className="relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              value={searchConcept}
              onChange={(e) => setSearchConcept(e.target.value)}
              placeholder="Cari konsep (mis. Air Hujan)..."
              className="w-full pl-8 pr-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-800 focus:outline-none focus:border-emerald-500 dark:bg-white/5 dark:border-white/10 dark:text-white"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {filteredConcepts.map(({ node: c, localCount }) => {
            const isActive = activeConcept?.id === c.id;
            const isMain = c.type === "Objek Utama";
            return (
              <button
                key={c.id}
                onClick={() => {
                  setSelectedConceptId(c.id);
                  setSelectedVerseNode(null);
                }}
                className={`w-full text-left px-3 py-2.5 rounded-xl transition-all flex items-center justify-between gap-2 cursor-pointer ${
                  isActive
                    ? "bg-emerald-50 border border-emerald-300 text-emerald-950 shadow-xs dark:bg-emerald-500/15 dark:border-emerald-500/40 dark:text-emerald-200"
                    : "hover:bg-slate-50 border border-transparent text-slate-700 dark:text-gray-300 dark:hover:bg-white/5"
                }`}
              >
                <div className="min-w-0">
                  <div className="text-xs font-bold truncate">{c.label}</div>
                  <div className="text-[10px] text-slate-400 dark:text-gray-500 mt-0.5">
                    {isMain ? "Objek Utama" : "Konsep"}
                  </div>
                </div>
                <span
                  className={`shrink-0 text-[11px] font-bold px-2 py-0.5 rounded-full ${
                    isActive
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-gray-300"
                  }`}
                >
                  {localCount} ayat
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Kanvas Kanan: Graf Fokus Konsep Terpilih */}
      <div
        className="lg:col-span-8 xl:col-span-9 rounded-2xl overflow-hidden border border-slate-200/90 bg-slate-100/60 shadow-xs relative flex flex-col dark:bg-gray-950 dark:border-white/10"
        style={{ height: 640 }}
      >
        {activeConcept && (
          <div className="px-4 py-3 bg-white border-b border-slate-200/80 flex items-center justify-between gap-3 flex-wrap dark:bg-gray-900/80 dark:border-white/10">
            <div>
              <div className="text-sm font-extrabold text-slate-900 dark:text-white flex items-center gap-2">
                <span>{activeConcept.label}</span>
                <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30">
                  Menghubungkan {connectedCount} ayat
                </span>
              </div>
              {activeConcept.deskripsi && (
                <p className="text-xs text-slate-500 dark:text-gray-400 mt-0.5 line-clamp-1">
                  {activeConcept.deskripsi}
                </p>
              )}
            </div>
            <span className="text-[11px] text-slate-400 dark:text-gray-500">
              Klik kotak ayat biru untuk membuka tafsir lengkap
            </span>
          </div>
        )}

        <div className="flex-1 relative">
          <ReactFlow
            key={activeConcept?.id || "empty"}
            nodes={nodes}
            edges={edges}
            onNodeClick={(_, n) => {
              const raw = n.data?.raw as GraphNodeItem | undefined;
              if (raw?.type === "Tafsir") setSelectedVerseNode(raw);
            }}
            onPaneClick={() => setSelectedVerseNode(null)}
            nodesDraggable={false}
            nodesConnectable={false}
            fitView
            fitViewOptions={{ padding: 0.16 }}
            minZoom={0.25}
          >
            <Background variant={BackgroundVariant.Dots} color="#cbd5e1" gap={20} size={1} />
            <Controls
              showInteractive={false}
              className="!bg-white !border-slate-200 !text-slate-800 dark:!bg-gray-900 dark:!border-white/10 dark:!text-white"
            />
          </ReactFlow>

          {selectedVerseNode && selectedVerseNode.ref && (
            <div className="absolute bottom-4 right-4 max-w-xs w-full p-4 rounded-2xl bg-white/95 backdrop-blur-xl border border-slate-200 shadow-xl text-slate-900 z-10 dark:bg-gray-900/95 dark:border-white/15 dark:text-white">
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-[10px] font-bold uppercase tracking-wider text-blue-700 bg-blue-50 px-2 py-0.5 rounded-full border border-blue-200">
                  Ayat Terhubung
                </span>
                <button
                  onClick={() => setSelectedVerseNode(null)}
                  className="text-xs text-slate-400 hover:text-slate-700 cursor-pointer"
                >
                  ✕
                </button>
              </div>
              <div className="text-sm font-bold mb-2">{selectedVerseNode.label}</div>
              <Link
                href={parseRefToHref(selectedVerseNode.ref) || "/eksplorasi"}
                className="w-full py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center justify-center gap-1.5"
              >
                <BookOpen size={13} /> Buka Tafsir &amp; Graph Ayat
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Mode 2 — Peta Keseluruhan 3 Kolom (Topik -> Ayat -> Konsep Bersama)
 * dengan tema pastel modern + hover highlight.
 */
function FullOverviewGlobalGraph({
  data,
  topicFilter,
}: {
  data: GlobalGraphResponse;
  topicFilter: string;
}) {
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);

  const layout = useMemo(() => {
    const isFiltered = topicFilter !== "all";
    const topics = data.nodes
      .filter((n) => n.type === "Topik")
      .sort((a, b) => {
        if (isFiltered && a.label.toLowerCase() === topicFilter.toLowerCase()) return -1;
        if (isFiltered && b.label.toLowerCase() === topicFilter.toLowerCase()) return 1;
        return (b.shared_verses?.length || 0) - (a.shared_verses?.length || 0);
      });

    const verses = data.nodes
      .filter((n) => n.type === "Tafsir")
      .sort(
        (a, b) =>
          (a.surah_number || 0) - (b.surah_number || 0) ||
          (a.ayah_number || 0) - (b.ayah_number || 0)
      );

    const allConcepts = data.nodes.filter(
      (n) => n.type === "Konsep" || n.type === "Objek Utama"
    );
    const sharedConcepts = allConcepts
      .filter((c) => (c.shared_verses?.length || 0) >= 2)
      .sort((a, b) => (b.shared_verses?.length || 0) - (a.shared_verses?.length || 0))
      .slice(0, isFiltered ? 14 : 40);

    const visibleIds = new Set<string>([
      ...topics.map((x) => x.id),
      ...verses.map((x) => x.id),
      ...sharedConcepts.map((x) => x.id),
    ]);

    const rfNodes: Node[] = [];
    const VERSE_GAP = 68;
    const totalVerseHeight = Math.max(verses.length * VERSE_GAP, 440);

    const topicGap = totalVerseHeight / Math.max(topics.length, 1);
    topics.forEach((tp, idx) => {
      const cnt = tp.shared_verses?.length || 0;
      const isPrimary = isFiltered && tp.label.toLowerCase() === topicFilter.toLowerCase();
      rfNodes.push({
        id: tp.id,
        position: { x: 0, y: idx * Math.max(topicGap, 100) + 15 },
        data: { label: `${tp.label}\n${cnt} ayat`, raw: tp },
        sourcePosition: Position.Right,
        targetPosition: Position.Right,
        style: {
          background: isPrimary ? "#ede9fe" : "#f5f3ff",
          color: "#4c1d95",
          border: isPrimary ? "2.5px solid #7c3aed" : "2px solid #c4b5fd",
          borderRadius: 14,
          fontSize: 13,
          fontWeight: 800,
          width: 190,
          padding: "11px 12px",
          whiteSpace: "pre-wrap",
          textAlign: "center",
          boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
          cursor: "pointer",
        },
      });
    });

    const verseYMap = new Map<string, number>();
    verses.forEach((v, idx) => {
      const y = idx * VERSE_GAP;
      verseYMap.set(v.ref || v.id, y);
      rfNodes.push({
        id: v.id,
        position: { x: 370, y },
        data: { label: v.label.replace(/^Tafsir\s+/i, ""), raw: v },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        style: {
          background: "#eff6ff",
          color: "#1e3a8a",
          border: "2px solid #93c5fd",
          borderRadius: 12,
          fontSize: 12.5,
          fontWeight: 700,
          width: 220,
          padding: "10px 12px",
          textAlign: "center",
          boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
          cursor: "pointer",
        },
      });
    });

    const withAvg = sharedConcepts
      .map((c) => {
        const ys = (c.shared_verses || [])
          .map((r) => verseYMap.get(r))
          .filter((v): v is number => typeof v === "number");
        const avgY = ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : 0;
        return { c, avgY };
      })
      .sort((a, b) => a.avgY - b.avgY);

    let lastY = -Infinity;
    withAvg.forEach(({ c, avgY }) => {
      const y = Math.max(avgY, lastY + 68);
      lastY = y;
      const isMain = c.type === "Objek Utama";
      const sc = c.shared_verses?.length || 0;
      rfNodes.push({
        id: c.id,
        position: { x: 770, y },
        data: { label: `${c.label}\n🔗 ${sc} ayat`, raw: c },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        style: {
          background: isMain ? "#fef3c7" : "#d1fae5",
          color: isMain ? "#78350f" : "#064e3b",
          border: isMain ? "2px solid #f59e0b" : "2px solid #34d399",
          borderRadius: 12,
          fontSize: 12,
          fontWeight: 700,
          width: 205,
          padding: "9px 12px",
          whiteSpace: "pre-wrap",
          textAlign: "center",
          boxShadow: "0 2px 8px rgba(15, 23, 42, 0.05)",
          cursor: "pointer",
        },
      });
    });

    const conceptIdSet = new Set(sharedConcepts.map((c) => c.id));
    const rfEdges: Edge[] = data.edges
      .filter((e) => {
        if (!visibleIds.has(e.source_node_id) || !visibleIds.has(e.target_node_id)) return false;
        if (conceptIdSet.has(e.source_node_id) && conceptIdSet.has(e.target_node_id)) return false;
        return true;
      })
      .map((e) => {
        const color = getDynamicEdgeColor(e.relation);
        const isTopicEdge = e.relation === ":MEMBAHAS_TOPIK";
        return {
          id: e.id,
          source: isTopicEdge ? e.target_node_id : e.source_node_id,
          target: isTopicEdge ? e.source_node_id : e.target_node_id,
          type: "smoothstep",
          markerStart: isTopicEdge ? { type: MarkerType.ArrowClosed, color, width: 14, height: 14 } : undefined,
          markerEnd: !isTopicEdge ? { type: MarkerType.ArrowClosed, color, width: 14, height: 14 } : undefined,
          style: { stroke: color, strokeWidth: 1.5, opacity: 0.35 },
          data: { relation: e.relation },
        };
      });

    return { nodes: rfNodes, edges: rfEdges };
  }, [data, topicFilter]);

  const activeFocusId = hoveredId ?? selectedNode?.id ?? null;

  const { nodes, edges } = useMemo(() => {
    if (!activeFocusId) return layout;
    const linked = new Set<string>([activeFocusId]);
    layout.edges.forEach((e) => {
      if (e.source === activeFocusId) linked.add(e.target);
      if (e.target === activeFocusId) linked.add(e.source);
    });
    return {
      nodes: layout.nodes.map((n) => ({
        ...n,
        style: {
          ...n.style,
          opacity: linked.has(n.id) ? 1 : 0.22,
          transition: "opacity 150ms ease",
        },
      })),
      edges: layout.edges.map((e) => {
        const on = e.source === activeFocusId || e.target === activeFocusId;
        return {
          ...e,
          animated: on,
          label: on ? (e.data?.relation as string) : undefined,
          labelStyle: { fontSize: 10, fontWeight: 700, fill: "#1e293b" },
          labelBgStyle: { fill: "#ffffff", fillOpacity: 0.92 },
          labelBgPadding: [5, 2] as [number, number],
          labelBgBorderRadius: 5,
          style: { ...e.style, opacity: on ? 1 : 0.08, strokeWidth: on ? 2.4 : 1.1 },
        };
      }),
    };
  }, [layout, activeFocusId]);

  return (
    <div className="space-y-3">
      <div className="px-4 py-2.5 rounded-xl bg-white border border-slate-200/90 flex flex-wrap items-center justify-between gap-2 text-xs dark:bg-white/5 dark:border-white/10">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-bold text-slate-600 dark:text-gray-300">Peta 3 Kolom:</span>
          <span className="flex items-center gap-1.5 font-semibold text-purple-800 dark:text-purple-300">
            <span className="w-2.5 h-2.5 rounded-full bg-purple-400" /> Topik
          </span>
          <span className="text-slate-300">←</span>
          <span className="flex items-center gap-1.5 font-semibold text-blue-800 dark:text-blue-300">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-400" /> Ayat (Tafsir)
          </span>
          <span className="text-slate-300">→</span>
          <span className="flex items-center gap-1.5 font-semibold text-emerald-800 dark:text-emerald-300">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-400" /> Konsep Bersama
          </span>
        </div>
        <span className="text-slate-500 dark:text-gray-400">
          ✨ Arahkan kursor (hover) ke kotak mana saja untuk menyorot jalurnya
        </span>
      </div>

      <div
        className="rounded-2xl overflow-hidden border border-slate-200/90 relative bg-slate-100/60 shadow-xs dark:bg-gray-950 dark:border-white/10"
        style={{ height: 640 }}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodeMouseEnter={(_, n) => setHoveredId(n.id)}
          onNodeMouseLeave={() => setHoveredId(null)}
          onNodeClick={(_, n) => setSelectedNode((n.data?.raw as GraphNodeItem) || null)}
          onPaneClick={() => setSelectedNode(null)}
          nodesDraggable={false}
          nodesConnectable={false}
          fitView
          minZoom={0.12}
        >
          <Background variant={BackgroundVariant.Dots} color="#cbd5e1" gap={20} size={1} />
          <Controls
            showInteractive={false}
            className="!bg-white !border-slate-200 !text-slate-800 dark:!bg-gray-900 dark:!border-white/10 dark:!text-white"
          />
          <MiniMap
            className="!bg-white !border-slate-200 dark:!bg-gray-900 dark:!border-white/10"
            nodeColor={(n) => (n.style?.background as string) ?? "#10b981"}
          />
        </ReactFlow>

        {selectedNode && (
          <div className="absolute top-4 right-4 max-w-sm w-[calc(100%-2rem)] p-5 rounded-2xl bg-white/95 backdrop-blur-xl border border-slate-200 shadow-xl text-slate-900 z-10 dark:bg-gray-900/95 dark:border-white/15 dark:text-white">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 uppercase">
                {selectedNode.type}
              </span>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-xs text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                ✕ Tutup
              </button>
            </div>
            <h3 className="text-base font-bold mb-1.5">{selectedNode.label}</h3>
            {selectedNode.deskripsi && (
              <p className="text-xs text-slate-600 dark:text-gray-300 leading-relaxed line-clamp-4 mb-3">
                {selectedNode.deskripsi}
              </p>
            )}
            {selectedNode.type === "Tafsir" && selectedNode.ref ? (
              <Link
                href={parseRefToHref(selectedNode.ref) || "/eksplorasi"}
                className="px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold inline-flex items-center gap-1.5"
              >
                <BookOpen size={13} /> Buka Tafsir &amp; Graph Ayat
              </Link>
            ) : (
              <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto">
                {(selectedNode.shared_verses || []).map((ref) => {
                  const href = parseRefToHref(ref);
                  return href ? (
                    <Link
                      key={ref}
                      href={href}
                      className="text-xs font-mono font-semibold px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 text-emerald-700 hover:border-emerald-400"
                    >
                      QS. {ref}
                    </Link>
                  ) : null;
                })}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Panel Demo Live Ekstraksi Umum (Domain-Agnostic + Read-Before-Write Neo4j)
 * untuk membuktikan kepada penguji bahwa metode berlaku untuk segala tema tafsir!
 */
function LiveExtractPanel({ onSavedToNeo4j }: { onSavedToNeo4j: () => void }) {
  const [surahNum, setSurahNum] = useState("4");
  const [ayahNum, setAyahNum] = useState("11");
  const [ayahEnd, setAyahEnd] = useState("");
  const [surahName, setSurahName] = useState("An-Nisa'");
  const [tahliliText, setTahliliText] = useState(SAMPLE_NON_SCIENCE.tafsir_tahlili);
  const [saveToNeo4j, setSaveToNeo4j] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<ExtractResponse | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setErr("");
    setResult(null);
    try {
      const res = await extractTafsirLive({
        tafsir_tahlili: tahliliText,
        surah_number: surahNum ? Number(surahNum) : null,
        ayah_number: ayahNum ? Number(ayahNum) : null,
        ayah_end: ayahEnd ? Number(ayahEnd) : null,
        surah_name: surahName.trim() || null,
        save_to_neo4j: saveToNeo4j,
      });
      setResult(res);
      if (saveToNeo4j) onSavedToNeo4j();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Gagal mengekstrak tafsir.");
    } finally {
      setSubmitting(false);
    }
  };

  const previewGraph = useMemo(() => {
    if (!result) return null;
    const nodes: GraphNodeItem[] = result.extracted.nodes.map((n, idx) => ({
      id: `${n.type}:${n.label}:${idx}`,
      label: n.label,
      type: n.type,
      deskripsi: n.deskripsi || "",
    }));
    const idByLabel = new Map<string, string>();
    nodes.forEach((n) => idByLabel.set(n.label.toLowerCase(), n.id));
    const edges = result.extracted.edges
      .map((e, idx) => {
        const s = idByLabel.get(e.source_node.toLowerCase());
        const t = idByLabel.get(e.target_node.toLowerCase());
        if (!s || !t) return null;
        return {
          id: `live-${idx}`,
          source_node_id: s,
          target_node_id: t,
          relation: e.relation,
        };
      })
      .filter((x): x is NonNullable<typeof x> => Boolean(x));
    return { nodes, edges };
  }, [result]);

  return (
    <div className="space-y-5">
      <div className="p-6 rounded-2xl bg-white border border-slate-200/90 shadow-xs dark:bg-white/3 dark:border-white/10">
        <div className="flex items-start justify-between gap-4 flex-wrap mb-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <FlaskConical size={18} className="text-emerald-600 dark:text-emerald-400" /> Uji
              Ekstraksi Tafsir Umum (Domain-Agnostic + Read-Before-Write)
            </h2>
            <p className="text-xs text-slate-500 dark:text-gray-400 mt-1">
              Masukkan teks Tafsir Tahlili dari tema apa saja (syariah, hukum waris/faraidh, keluarga,
              akhlak, maupun sains) untuk menguji metode ekstraksi otomatis tanpa <em>topic lock</em>.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setSurahNum(String(SAMPLE_NON_SCIENCE.surah_number));
              setAyahNum(String(SAMPLE_NON_SCIENCE.ayah_number));
              setAyahEnd("");
              setSurahName(SAMPLE_NON_SCIENCE.surah_name);
              setTahliliText(SAMPLE_NON_SCIENCE.tafsir_tahlili);
            }}
            className="text-xs px-3 py-1.5 rounded-lg bg-violet-50 text-violet-700 border border-violet-200 font-semibold hover:bg-violet-100 cursor-pointer dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-500/30"
          >
            Muat Contoh Non-Sains (QS. An-Nisa&apos;: 11 — Hukum Waris)
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] font-bold text-slate-600 dark:text-gray-400 mb-1">
                No. Surah (opsional)
              </label>
              <input
                type="number"
                min={1}
                max={114}
                value={surahNum}
                onChange={(e) => setSurahNum(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-sm dark:bg-white/5 dark:border-white/10 dark:text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-600 dark:text-gray-400 mb-1">
                Ayat Awal
              </label>
              <input
                type="number"
                min={1}
                value={ayahNum}
                onChange={(e) => setAyahNum(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-sm dark:bg-white/5 dark:border-white/10 dark:text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-600 dark:text-gray-400 mb-1">
                Ayat Akhir (multi-ayat)
              </label>
              <input
                type="number"
                min={1}
                placeholder="Kosong jika 1 ayat"
                value={ayahEnd}
                onChange={(e) => setAyahEnd(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-sm dark:bg-white/5 dark:border-white/10 dark:text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-600 dark:text-gray-400 mb-1">
                Nama Surah
              </label>
              <input
                type="text"
                value={surahName}
                onChange={(e) => setSurahName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-50 border border-slate-300 text-sm dark:bg-white/5 dark:border-white/10 dark:text-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-600 dark:text-gray-400 mb-1">
              Teks Tafsir Tahlili Kemenag RI
            </label>
            <textarea
              rows={5}
              required
              minLength={30}
              value={tahliliText}
              onChange={(e) => setTahliliText(e.target.value)}
              className="w-full p-3 rounded-xl bg-slate-50 border border-slate-300 text-sm leading-relaxed dark:bg-white/5 dark:border-white/10 dark:text-white"
              placeholder="Tempel teks Tafsir Tahlili Kemenag RI di sini..."
            />
          </div>

          <div className="flex items-center justify-between gap-4 flex-wrap">
            <label className="flex items-center gap-2 text-xs text-slate-700 dark:text-gray-300 cursor-pointer">
              <input
                type="checkbox"
                checked={saveToNeo4j}
                onChange={(e) => setSaveToNeo4j(e.target.checked)}
                className="rounded border-slate-300"
              />
              Simpan (MERGE) hasil ekstraksi ke Neo4j lokal (centang hanya jika ingin menggabungkan permanen)
            </label>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-sm font-bold flex items-center gap-2 cursor-pointer"
            >
              {submitting ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
              {submitting ? "Mengekstrak via Groq + Read-Before-Write..." : "Ekstrak Knowledge Graph"}
            </button>
          </div>
        </form>

        {err && (
          <div className="mt-4 p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">
            {err}
          </div>
        )}
      </div>

      {result && previewGraph && (
        <div className="space-y-4">
          <div className="p-4 rounded-xl bg-emerald-50/70 border border-emerald-200 dark:bg-emerald-500/10 dark:border-emerald-500/25 text-xs space-y-1.5">
            <div className="font-bold text-emerald-900 dark:text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 size={14} /> Ekstraksi Berhasil — Topik Terdeteksi:{" "}
              {result.extracted.topics.join(", ")} | Objek Utama: {result.extracted.main_object}
            </div>
            <div className="text-slate-700 dark:text-gray-300">
              Konteks Read-Before-Write Neo4j yang dibaca sebelumnya:{" "}
              <strong>{result.read_before_write_context.existing_topics_count} Topik</strong> &amp;{" "}
              <strong>{result.read_before_write_context.existing_concepts_count} Konsep</strong>.
              Node eksisting yang dicantolkan ulang:{" "}
              <strong>
                {result.extracted.existing_nodes_reused.length > 0
                  ? result.extracted.existing_nodes_reused.join(", ")
                  : "(Topik/konsep baru — belum ada di Neo4j)"}
              </strong>
              .
            </div>
          </div>

          <AyatKnowledgeGraph
            graphNodes={previewGraph.nodes}
            graphEdges={previewGraph.edges}
            topic={result.extracted.topic}
            height={520}
          />
        </div>
      )}
    </div>
  );
}

function KnowledgeGraphContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const tabParam = searchParams.get("tab");
  const mode: "global" | "extract" = tabParam === "extract" ? "extract" : "global";

  const [ayatList, setAyatList] = useState<AyatSummary[]>([]);
  const [globalData, setGlobalData] = useState<GlobalGraphResponse | null>(null);
  const [topicFilter, setTopicFilter] = useState("all");
  const [globalView, setGlobalView] = useState<"concept" | "overview">("concept");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    setLoading(true);
    setError("");
    Promise.all([
      fetchAyatList(),
      fetchGlobalGraph(topicFilter === "all" ? undefined : topicFilter, true),
    ])
      .then(([list, g]) => {
        setAyatList(list);
        setGlobalData(g);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Gagal memuat data Neo4j.");
        setLoading(false);
      });
  }, [topicFilter, refreshTick]);

  const allTopics = useMemo(() => {
    const s = new Set<string>();
    ayatList.forEach((a) => {
      (a.topics_list?.length ? a.topics_list : [a.topic]).forEach((t) => {
        if (t) s.add(t);
      });
    });
    return [...s].sort();
  }, [ayatList]);

  const tabCls = (active: boolean) =>
    `px-4 py-2 rounded-xl text-sm font-bold flex items-center gap-1.5 border transition-all cursor-pointer ${
      active
        ? "bg-emerald-600 text-white border-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40"
        : "bg-white text-slate-600 border-slate-200 hover:border-emerald-300 dark:bg-white/5 dark:text-gray-400 dark:border-white/10"
    }`;

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-gray-950 px-6 py-12 transition-colors duration-200">
      <div className="max-w-7xl mx-auto space-y-5">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 dark:text-white mb-2 flex items-center gap-2.5 tracking-tight">
            <GitFork className="text-emerald-600 dark:text-emerald-400" size={28} /> Knowledge Graph
            Terpadu (Neo4j)
          </h1>
          <p className="text-slate-600 dark:text-gray-400 text-sm">
            Satu graf pengetahuan terpadu yang menyatukan seluruh ayat melalui node Topik dan Konsep
            bersama di Neo4j, dilengkapi uji ekstraksi tafsir umum.
          </p>
        </div>

        {/* Mode Tabs & Filter */}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <button
              className={tabCls(mode === "global")}
              onClick={() => router.replace("/visualisasi", { scroll: false })}
            >
              <Globe2 size={15} /> Peta Global Neo4j
            </button>
            <button
              className={tabCls(mode === "extract")}
              onClick={() => router.replace("/visualisasi?tab=extract", { scroll: false })}
            >
              <FlaskConical size={15} /> Uji Ekstraksi Umum
            </button>
          </div>

          {mode === "global" && (
            <div className="flex items-center gap-2.5 flex-wrap">
              <div className="inline-flex p-1 rounded-xl bg-slate-200/70 dark:bg-white/10 text-xs font-bold">
                <button
                  onClick={() => setGlobalView("concept")}
                  className={`px-3 py-1.5 rounded-lg transition-all cursor-pointer ${
                    globalView === "concept"
                      ? "bg-white text-emerald-700 shadow-xs dark:bg-gray-900 dark:text-emerald-300"
                      : "text-slate-600 hover:text-slate-900 dark:text-gray-400"
                  }`}
                >
                  Fokus Konsep
                </button>
                <button
                  onClick={() => setGlobalView("overview")}
                  className={`px-3 py-1.5 rounded-lg transition-all cursor-pointer ${
                    globalView === "overview"
                      ? "bg-white text-emerald-700 shadow-xs dark:bg-gray-900 dark:text-emerald-300"
                      : "text-slate-600 hover:text-slate-900 dark:text-gray-400"
                  }`}
                >
                  Peta Keseluruhan
                </button>
              </div>
              <select
                value={topicFilter}
                onChange={(e) => setTopicFilter(e.target.value)}
                className="px-3.5 py-2 rounded-xl bg-white border border-slate-300 text-slate-800 text-xs font-semibold dark:bg-white/5 dark:border-white/10 dark:text-white"
              >
                <option value="all">Semua Topik ({ayatList.length} ayat)</option>
                {allTopics.map((t) => (
                  <option key={t} value={t}>
                    Topik: {t}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {mode === "extract" ? (
          <LiveExtractPanel onSavedToNeo4j={() => setRefreshTick((t) => t + 1)} />
        ) : loading ? (
          <div className="h-[520px] flex items-center justify-center text-slate-500 dark:text-gray-500 gap-2">
            <Loader2 size={18} className="animate-spin text-emerald-600" /> Memuat Knowledge Graph
            dari Neo4j...
          </div>
        ) : error ? (
          <div className="p-6 rounded-2xl bg-red-50 border border-red-200 text-red-800 text-sm">
            Gagal terhubung ke API Neo4j: {error}. Pastikan server FastAPI berjalan di{" "}
            <code className="font-mono">http://localhost:8000</code>.
          </div>
        ) : ayatList.length === 0 ? (
          <div className="py-20 text-center text-slate-500 dark:text-gray-400">
            Belum ada data ayat di Neo4j. Jalankan <code className="font-mono">python import_dataset.py</code> di folder backend.
          </div>
        ) : mode === "global" && globalData ? (
          globalView === "concept" ? (
            <UnifiedNeo4jGlobalGraph data={globalData} topicFilter={topicFilter} />
          ) : (
            <FullOverviewGlobalGraph data={globalData} topicFilter={topicFilter} />
          )
        ) : null}
      </div>
    </div>
  );
}

export default function VisualisasiPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center min-h-screen text-slate-500 gap-2">
          <Loader2 className="animate-spin" size={16} /> Memuat...
        </div>
      }
    >
      <KnowledgeGraphContent />
    </Suspense>
  );
}
