"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import ReactFlow, {
  Node,
  Edge,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  useNodesState,
  useEdgesState,
  BackgroundVariant,
  MarkerType,
  type NodeProps,
} from "reactflow";
import "reactflow/dist/style.css";
import { Loader2, Network, Link2, BookOpen, Layers, Target, Sparkles } from "lucide-react";
import {
  fetchAyatDetail,
  type GraphNodeItem,
  type GraphEdgeItem,
} from "@/lib/api";

type SelectedNodeInfo = {
  id: string;
  label: string;
  type: string;
  deskripsi: string;
  sharedVerses: string[];
  incoming: { sourceLabel: string; relation: string }[];
  outgoing: { targetLabel: string; relation: string }[];
};

type TafsirNodeData = {
  rawLabel: string;
  type: "Ayat" | "Tafsir" | "Topik" | "Objek Utama" | "Entitas" | "Konsep" | "Bukti";
  deskripsi: string;
  sharedVerses: string[];
  accentHex: string;
  isHorizontalTopic?: boolean;
};

const NODE_THEMES: Record<
  TafsirNodeData["type"],
  {
    bg: string;
    border: string;
    topBar: string;
    shadow: string;
    badgeBg: string;
    badgeText: string;
    titleColor: string;
    pillBg: string;
    pillText: string;
    accentHex: string;
    minimap: string;
  }
> = {
  Ayat: {
    bg: "linear-gradient(180deg, #e0f2fe 0%, #bae6fd 100%)",
    border: "#38bdf8",
    topBar: "#0284c7",
    shadow: "0 10px 24px -6px rgba(2, 132, 199, 0.24), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.88)",
    badgeText: "#0369a1",
    titleColor: "#0c4a6e",
    pillBg: "rgba(255, 255, 255, 0.92)",
    pillText: "#0369a1",
    accentHex: "#0284c7",
    minimap: "#38bdf8",
  },
  Tafsir: {
    bg: "linear-gradient(180deg, #dbeafe 0%, #bfdbfe 100%)",
    border: "#60a5fa",
    topBar: "#2563eb",
    shadow: "0 10px 24px -6px rgba(37, 99, 235, 0.24), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.85)",
    badgeText: "#1e40af",
    titleColor: "#0f172a",
    pillBg: "rgba(255, 255, 255, 0.9)",
    pillText: "#1e40af",
    accentHex: "#2563eb",
    minimap: "#60a5fa",
  },
  Topik: {
    bg: "linear-gradient(180deg, #ede9fe 0%, #ddd6fe 100%)",
    border: "#a78bfa",
    topBar: "#7c3aed",
    shadow: "0 10px 24px -6px rgba(124, 58, 237, 0.22), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.85)",
    badgeText: "#5b21b6",
    titleColor: "#1e1b4b",
    pillBg: "rgba(255, 255, 255, 0.9)",
    pillText: "#5b21b6",
    accentHex: "#7c3aed",
    minimap: "#a78bfa",
  },
  "Objek Utama": {
    bg: "linear-gradient(180deg, #fef3c7 0%, #fde68a 100%)",
    border: "#f59e0b",
    topBar: "#d97706",
    shadow: "0 10px 24px -6px rgba(217, 119, 6, 0.26), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.88)",
    badgeText: "#92400e",
    titleColor: "#451a03",
    pillBg: "rgba(255, 255, 255, 0.92)",
    pillText: "#92400e",
    accentHex: "#d97706",
    minimap: "#f59e0b",
  },
  Entitas: {
    bg: "linear-gradient(180deg, #fef3c7 0%, #fde68a 100%)",
    border: "#f59e0b",
    topBar: "#d97706",
    shadow: "0 10px 24px -6px rgba(217, 119, 6, 0.26), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.88)",
    badgeText: "#92400e",
    titleColor: "#451a03",
    pillBg: "rgba(255, 255, 255, 0.92)",
    pillText: "#92400e",
    accentHex: "#d97706",
    minimap: "#f59e0b",
  },
  Bukti: {
    bg: "linear-gradient(180deg, #f1f5f9 0%, #e2e8f0 100%)",
    border: "#94a3b8",
    topBar: "#475569",
    shadow: "0 10px 22px -6px rgba(71, 85, 105, 0.18), 0 2px 6px rgba(15, 23, 42, 0.05)",
    badgeBg: "rgba(255, 255, 255, 0.9)",
    badgeText: "#334155",
    titleColor: "#1e293b",
    pillBg: "rgba(255, 255, 255, 0.92)",
    pillText: "#334155",
    accentHex: "#475569",
    minimap: "#94a3b8",
  },
  Konsep: {
    bg: "linear-gradient(180deg, #d1fae5 0%, #a7f3d0 100%)",
    border: "#34d399",
    topBar: "#059669",
    shadow: "0 10px 22px -6px rgba(5, 150, 105, 0.22), 0 2px 6px rgba(15, 23, 42, 0.06)",
    badgeBg: "rgba(255, 255, 255, 0.85)",
    badgeText: "#065f46",
    titleColor: "#022c22",
    pillBg: "rgba(255, 255, 255, 0.9)",
    pillText: "#065f46",
    accentHex: "#059669",
    minimap: "#34d399",
  },
};

const FIXED_EDGE_COLORS: Record<string, string> = {
  ":MEMBAHAS_TOPIK": "#6d28d9",
  ":MENCAKUP": "#7c3aed",
  ":MENJELASKAN": "#1d4ed8",
  ":MENYEBUTKAN": "#2563eb",
  ":BERLANJUT_KE": "#0369a1",
  ":MENYEBABKAN": "#b45309",
  ":MENGHASILKAN": "#047857",
  ":MENYUBURKAN": "#0f766e",
  ":MELINDUNGI": "#0f766e",
  ":MEMISAHKAN": "#0e7490",
  ":DIBATASI_OLEH": "#0f766e",
  ":DIPISAHKAN_OLEH": "#0f766e",
  ":MENGGERAKKAN": "#c2410c",
  ":BERASAL_DARI": "#0369a1",
  ":BERKAITAN_DENGAN": "#475569",
  ":MEWAJIBKAN": "#b91c1c",
  ":MELARANG": "#be123c",
};

const DYNAMIC_EDGE_PALETTE = [
  "#1d4ed8",
  "#0f766e",
  "#b45309",
  "#6d28d9",
  "#047857",
  "#4338ca",
  "#0369a1",
  "#c2410c",
];

export function getDynamicEdgeColor(rel?: string | null): string {
  if (!rel) return "#64748b";
  const norm = rel.startsWith(":") ? rel.toUpperCase() : `:${rel.toUpperCase()}`;
  if (FIXED_EDGE_COLORS[norm]) return FIXED_EDGE_COLORS[norm];
  let h = 0;
  for (let i = 0; i < norm.length; i++) h = (h * 31 + norm.charCodeAt(i)) >>> 0;
  return DYNAMIC_EDGE_PALETTE[h % DYNAMIC_EDGE_PALETTE.length];
}

const lower = (s?: string | null) => (s || "").toLowerCase();

function TafsirCardNode({ data }: NodeProps<TafsirNodeData>) {
  const theme = NODE_THEMES[data.type] || NODE_THEMES.Konsep;
  const sharedCount = (data.sharedVerses || []).length;
  const Icon =
    data.type === "Tafsir"
      ? BookOpen
      : data.type === "Topik"
      ? Layers
      : data.type === "Objek Utama"
      ? Target
      : Sparkles;

  const handleStyle = {
    width: 8,
    height: 8,
    background: "#ffffff",
    border: `2px solid ${theme.accentHex}`,
    opacity: 0.85,
  };

  return (
    <div
      style={{
        background: theme.bg,
        border: `1.5px solid ${theme.border}`,
        borderTop: `3.5px solid ${theme.topBar}`,
        boxShadow: theme.shadow,
      }}
      className="rounded-2xl px-4 py-3 min-w-[180px] max-w-[230px] text-center transition-all duration-150 hover:scale-[1.03] hover:shadow-md cursor-pointer select-none"
    >
      {/* Top & Bottom default handles */}
      <Handle type="target" position={Position.Top} id="top" style={handleStyle} />
      <Handle type="source" position={Position.Bottom} id="bottom" style={handleStyle} />
      {/* Side handles khusus agar panah Tafsir -> Topik (1 topik) mengalir lurus mulus */}
      <Handle
        type="source"
        position={Position.Right}
        id="right"
        style={{ ...handleStyle, opacity: data.type === "Tafsir" ? 0.85 : 0 }}
      />
      <Handle
        type="target"
        position={Position.Left}
        id="left"
        style={{ ...handleStyle, opacity: data.isHorizontalTopic ? 0.85 : 0 }}
      />

      {/* Tipe Badge */}
      <div className="flex justify-center mb-1.5">
        <span
          style={{ background: theme.badgeBg, color: theme.badgeText }}
          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10.5px] font-extrabold uppercase tracking-wider"
        >
          <Icon size={11} />
          {data.type}
        </span>
      </div>

      {/* Label Utama */}
      <div
        style={{ color: theme.titleColor }}
        className="text-[15px] font-extrabold leading-snug tracking-tight"
      >
        {data.rawLabel}
      </div>

      {/* Shared Verses Pill */}
      {data.type !== "Tafsir" && sharedCount > 1 && (
        <div className="mt-2 flex justify-center">
          <span
            style={{
              background: theme.pillBg,
              color: theme.pillText,
              borderColor: theme.border,
            }}
            className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-bold"
          >
            <Link2 size={11} />
            {sharedCount} ayat
          </span>
        </div>
      )}
    </div>
  );
}

const NODE_TYPES = { tafsirCard: TafsirCardNode };

export function GraphLegend({ relations = [], isV2 = false }: { relations?: string[]; isV2?: boolean }) {
  const relList = relations.length
    ? relations
    : [":MEMBAHAS_TOPIK", ":MENJELASKAN", ":MENYEBABKAN", ":BERLANJUT_KE"];

  const legendItems = isV2
    ? [
        ["bg-sky-100 border-sky-400", "Ayat"],
        ["bg-blue-100 border-blue-400", "Tafsir"],
        ["bg-amber-100 border-amber-400", "Entitas"],
        ["bg-emerald-100 border-emerald-400", "Konsep"],
        ["bg-slate-100 border-slate-400", "Bukti"],
      ]
    : [
        ["bg-blue-100 border-blue-400", "Tafsir (Ayat)"],
        ["bg-violet-100 border-violet-400", "Topik"],
        ["bg-amber-100 border-amber-400", "Objek Utama"],
        ["bg-emerald-100 border-emerald-400", "Konsep"],
      ];

  return (
    <div className="p-3.5 rounded-2xl bg-white/90 border border-slate-200/90 flex flex-wrap items-center justify-between gap-3 text-xs shadow-xs dark:bg-white/5 dark:border-white/10 dark:shadow-none">
      <div className="flex items-center gap-4 flex-wrap">
        <span className="font-bold text-slate-700 dark:text-gray-300">Tipe Node:</span>
        {legendItems.map(([cls, l]) => (
          <span key={l} className="flex items-center gap-1.5 font-semibold text-slate-700 dark:text-white">
            <span className={`w-3.5 h-3.5 rounded-md border-2 ${cls} inline-block`} /> {l}
          </span>
        ))}
      </div>
      <div className="flex items-center gap-1.5 flex-wrap">
        <span className="font-bold text-slate-800 dark:text-gray-300 mr-1">Relasi:</span>
        {relList.slice(0, 8).map((r) => {
          const hex = getDynamicEdgeColor(r);
          return (
            <span
              key={r}
              style={{ borderColor: `${hex}44`, color: hex, backgroundColor: `${hex}12` }}
              className="px-2 py-0.5 rounded-full border font-bold font-mono text-[10.5px]"
            >
              {r}
            </span>
          );
        })}
        {relList.length > 8 && (
          <span className="text-[11px] text-slate-500 dark:text-gray-400">
            +{relList.length - 8} lainnya
          </span>
        )}
      </div>
    </div>
  );
}

/**
 * Tata letak multi-branch DAG berlapis:
 * - Jika ayat memiliki >=2 Topik, gunakan hierarki 3 tingkat: Tafsir -> Topik -> Konsep per Topik
 *   sehingga pembagian node di bawah setiap topik terlihat jelas & tidak bertabrakan.
 * - Jika ayat memiliki 1 Topik, taruh Topik sejajar rapi di kanan atas Tafsir dengan panah lurus.
 */
function layoutBranchingGraph(rawNodes: GraphNodeItem[], rawEdges: GraphEdgeItem[]) {
  const isTafsir = (t?: string) => lower(t).includes("tafsir") || lower(t).includes("ayat");
  const isTopik = (t?: string) => lower(t).includes("topik");

  const tafsirNode = rawNodes.find((n) => isTafsir(n.type));
  const topikNodes = rawNodes.filter((n) => isTopik(n.type));
  const conceptNodes = rawNodes.filter((n) => n.id !== tafsirNode?.id && !isTopik(n.type));

  const positions = new Map<string, { x: number; y: number }>();
  const CENTER_X = 480;
  const ROW_GAP = 185;
  const COL_GAP = 265;

  // Hitung level kedalaman konsep (longest-path DAG antar-konsep)
  const conceptIds = new Set(conceptNodes.map((c) => c.id));
  const conceptAdj = new Map<string, string[]>();
  const conceptInDeg = new Map<string, number>();
  conceptNodes.forEach((c) => {
    conceptAdj.set(c.id, []);
    conceptInDeg.set(c.id, 0);
  });
  rawEdges.forEach((e) => {
    if (conceptIds.has(e.source_node_id) && conceptIds.has(e.target_node_id)) {
      conceptAdj.get(e.source_node_id)!.push(e.target_node_id);
      conceptInDeg.set(e.target_node_id, (conceptInDeg.get(e.target_node_id) || 0) + 1);
    }
  });

  const depth = new Map<string, number>();
  const topoQueue: string[] = [];
  conceptNodes.forEach((c) => {
    if ((conceptInDeg.get(c.id) || 0) === 0) {
      depth.set(c.id, 1);
      topoQueue.push(c.id);
    }
  });

  const processed = new Set<string>();
  while (topoQueue.length > 0) {
    const curr = topoQueue.shift()!;
    if (processed.has(curr)) continue;
    processed.add(curr);
    const d = depth.get(curr) ?? 1;
    for (const nxt of conceptAdj.get(curr) || []) {
      const nextDepth = Math.max(depth.get(nxt) ?? 1, d + 1);
      depth.set(nxt, Math.min(nextDepth, conceptNodes.length + 1));
      const rem = (conceptInDeg.get(nxt) || 1) - 1;
      conceptInDeg.set(nxt, rem);
      if (rem <= 0) topoQueue.push(nxt);
    }
  }

  const isMultiTopic = topikNodes.length >= 2 && conceptNodes.some((c) => Boolean(c.topic_group));

  if (isMultiTopic) {
    const clusters = topikNodes.map((tp) => {
      const members = conceptNodes.filter((c) => lower(c.topic_group) === lower(tp.label));
      return { tp, members };
    });
    const assignedIds = new Set(clusters.flatMap((cl) => cl.members.map((m) => m.id)));
    conceptNodes.forEach((c) => {
      if (!assignedIds.has(c.id) && clusters.length > 0) {
        clusters[0].members.push(c);
      }
    });

    const CLUSTER_GAP = 100;
    const clusterWidths = clusters.map((cl) => {
      const byLvl = new Map<number, GraphNodeItem[]>();
      cl.members.forEach((m) => {
        const d = depth.get(m.id) ?? 1;
        if (!byLvl.has(d)) byLvl.set(d, []);
        byLvl.get(d)!.push(m);
      });
      const maxPerRow = Math.max(1, ...[...byLvl.values()].map((arr) => arr.length));
      return Math.max(230, maxPerRow * COL_GAP);
    });

    const totalWidth =
      clusterWidths.reduce((s, w) => s + w, 0) + Math.max(0, clusters.length - 1) * CLUSTER_GAP;
    let cursorX = CENTER_X - totalWidth / 2;

    if (tafsirNode) {
      positions.set(tafsirNode.id, { x: CENTER_X, y: 20 });
    }

    clusters.forEach((cl, idx) => {
      const w = clusterWidths[idx];
      const cx = cursorX + w / 2;
      positions.set(cl.tp.id, { x: cx, y: 195 });

      const byLvl = new Map<number, GraphNodeItem[]>();
      cl.members.forEach((m) => {
        const d = depth.get(m.id) ?? 1;
        if (!byLvl.has(d)) byLvl.set(d, []);
        byLvl.get(d)!.push(m);
      });

      const lvls = [...byLvl.keys()].sort((a, b) => a - b);
      lvls.forEach((lvl, layerIdx) => {
        const items = byLvl.get(lvl) || [];
        const rowW = (items.length - 1) * COL_GAP;
        const startX = cx - rowW / 2;
        const y = 385 + layerIdx * ROW_GAP;
        items.forEach((item, i) => {
          positions.set(item.id, { x: startX + i * COL_GAP, y });
        });
      });

      cursorX += w + CLUSTER_GAP;
    });

    return { positions, isMultiTopic: true };
  }

  // Mode 1 Topik: Tafsir di tengah atas, Topik sejajar rapi di kanan atas dengan panah horizontal lurus
  if (tafsirNode) {
    positions.set(tafsirNode.id, { x: CENTER_X, y: 20 });
  }
  topikNodes.forEach((tp, idx) => {
    positions.set(tp.id, { x: CENTER_X + 365 + idx * 240, y: 20 });
  });

  const layers = new Map<number, GraphNodeItem[]>();
  conceptNodes.forEach((c) => {
    const d = depth.get(c.id) ?? 1;
    if (!layers.has(d)) layers.set(d, []);
    layers.get(d)!.push(c);
  });

  const sortedLayers = [...layers.keys()].sort((a, b) => a - b);
  sortedLayers.forEach((lvl, layerIdx) => {
    const items = layers.get(lvl) || [];
    const totalWidth = (items.length - 1) * COL_GAP;
    const startX = CENTER_X - totalWidth / 2;
    const y = 215 + layerIdx * ROW_GAP;
    items.forEach((item, i) => {
      positions.set(item.id, { x: startX + i * COL_GAP, y });
    });
  });

  return { positions, isMultiTopic: false };
}

function parseRefToHref(ref: string): string | null {
  const m = ref.match(/^(\d+):(\d+)/);
  if (!m) return null;
  return `/eksplorasi/${m[1]}/${m[2]}`;
}

export default function AyatKnowledgeGraph({
  surah,
  ayat,
  graphNodes,
  graphEdges,
  topic,
  height = 560,
}: {
  surah?: number;
  ayat?: number;
  graphNodes?: GraphNodeItem[];
  graphEdges?: GraphEdgeItem[];
  topic?: string | null;
  height?: number;
}) {
  const [nodes, setNodes, onNodesChange] = useNodesState<TafsirNodeData>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [loading, setLoading] = useState(!graphNodes);
  const [error, setError] = useState("");
  const [selectedNode, setSelectedNode] = useState<SelectedNodeInfo | null>(null);
  const [rawNodesState, setRawNodesState] = useState<GraphNodeItem[]>(graphNodes ?? []);
  const [rawEdgesState, setRawEdgesState] = useState<GraphEdgeItem[]>(graphEdges ?? []);

  useEffect(() => {
    if (graphNodes && graphEdges) {
      setRawNodesState(graphNodes);
      setRawEdgesState(graphEdges);
      setLoading(false);
      setError("");
      return;
    }
    if (!surah || !ayat) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    fetchAyatDetail(surah, ayat)
      .then((det) => {
        if (cancelled) return;
        setRawNodesState(det.graph.nodes);
        setRawEdgesState(det.graph.edges);
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Gagal memuat graf Neo4j");
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [surah, ayat, graphNodes, graphEdges]);

  const distinctRelations = useMemo(
    () => [...new Set(rawEdgesState.map((e) => e.relation))],
    [rawEdgesState]
  );

  useEffect(() => {
    setSelectedNode(null);
    if (!rawNodesState.length) {
      setNodes([]);
      setEdges([]);
      return;
    }

    const { positions, isMultiTopic } = layoutBranchingGraph(rawNodesState, rawEdgesState);
    const rfNodes: Node<TafsirNodeData>[] = rawNodesState.map((n) => {
      const nt = lower(n.type);
      const typeLabel: TafsirNodeData["type"] = nt === "ayat"
        ? "Ayat"
        : nt === "entitas"
        ? "Entitas"
        : nt === "bukti"
        ? "Bukti"
        : nt.includes("objek utama")
        ? "Objek Utama"
        : nt.includes("topik")
        ? "Topik"
        : nt.includes("tafsir")
        ? "Tafsir"
        : "Konsep";
      const theme = NODE_THEMES[typeLabel];

      return {
        id: n.id,
        type: "tafsirCard",
        position: positions.get(n.id) || { x: 480, y: 180 },
        data: {
          rawLabel: n.label,
          type: typeLabel,
          deskripsi: n.deskripsi || "",
          sharedVerses: n.shared_verses || [],
          accentHex: theme.accentHex,
          isHorizontalTopic: typeLabel === "Topik" && !isMultiTopic,
        },
      };
    });

    const isTafsirId = (id: string) => {
      const n = rawNodesState.find((x) => x.id === id);
      return n ? lower(n.type).includes("tafsir") || lower(n.type).includes("ayat") : false;
    };
    const isTopikId = (id: string) => {
      const n = rawNodesState.find((x) => x.id === id);
      return n ? lower(n.type).includes("topik") : false;
    };
    const conceptIdsSet = new Set(
      rawNodesState
        .filter(
          (n) =>
            !lower(n.type).includes("tafsir") &&
            !lower(n.type).includes("ayat") &&
            !lower(n.type).includes("topik")
        )
        .map((n) => n.id)
    );
    const hasConceptParent = new Set<string>();
    rawEdgesState.forEach((e) => {
      if (conceptIdsSet.has(e.source_node_id) && conceptIdsSet.has(e.target_node_id)) {
        hasConceptParent.add(e.target_node_id);
      }
    });

    const topicIdByLower = new Map<string, string>();
    rawNodesState.forEach((n) => {
      if (lower(n.type).includes("topik")) {
        topicIdByLower.set(lower(n.label), n.id);
      }
    });
    const nodeById = new Map(rawNodesState.map((n) => [n.id, n]));

    const displayEdges: GraphEdgeItem[] = [];
    rawEdgesState.forEach((e) => {
      if (
        isTafsirId(e.source_node_id) &&
        hasConceptParent.has(e.target_node_id) &&
        (e.relation === ":MENJELASKAN" || e.relation === ":MENYEBUTKAN")
      ) {
        return;
      }
      if (
        isMultiTopic &&
        isTafsirId(e.source_node_id) &&
        conceptIdsSet.has(e.target_node_id) &&
        (e.relation === ":MENJELASKAN" || e.relation === ":MENYEBUTKAN")
      ) {
        const targetNode = nodeById.get(e.target_node_id);
        const tpId = targetNode?.topic_group
          ? topicIdByLower.get(lower(targetNode.topic_group))
          : undefined;
        if (tpId) {
          displayEdges.push({
            ...e,
            source_node_id: tpId,
            relation: ":MENCAKUP",
          });
          return;
        }
      }
      displayEdges.push(e);
    });

    const rfEdges: Edge[] = displayEdges.map((e) => {
      const color = getDynamicEdgeColor(e.relation);
      const isHorizontalTopicEdge =
        !isMultiTopic && isTafsirId(e.source_node_id) && isTopikId(e.target_node_id);

      return {
        id: e.id,
        source: e.source_node_id,
        target: e.target_node_id,
        sourceHandle: isHorizontalTopicEdge ? "right" : "bottom",
        targetHandle: isHorizontalTopicEdge ? "left" : "top",
        label: e.relation,
        animated: false,
        type: "default",
        labelStyle: { fontSize: 11.5, fontWeight: 800, fill: color, letterSpacing: "0.01em" },
        labelBgStyle: {
          fill: "#ffffff",
          fillOpacity: 0.98,
          stroke: `${color}66`,
          strokeWidth: 1.2,
        },
        labelBgPadding: [8, 4] as [number, number],
        labelBgBorderRadius: 999,
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 17, height: 17 },
        style: { stroke: color, strokeWidth: 2.1 },
      };
    });

    setNodes(rfNodes);
    setEdges(rfEdges);
  }, [rawNodesState, rawEdgesState, setNodes, setEdges]);

  const { displayedNodes, displayedEdges } = useMemo(() => {
    if (!selectedNode) {
      return { displayedNodes: nodes, displayedEdges: edges };
    }
    const focus = selectedNode.id;
    const linked = new Set<string>([focus]);
    edges.forEach((e) => {
      if (e.source === focus) linked.add(e.target);
      if (e.target === focus) linked.add(e.source);
    });
    return {
      displayedNodes: nodes.map((n) => ({
        ...n,
        style: { ...n.style, opacity: linked.has(n.id) ? 1 : 0.24, transition: "opacity 180ms ease" },
      })),
      displayedEdges: edges.map((e) => {
        const on = e.source === focus || e.target === focus;
        return {
          ...e,
          animated: on,
          style: {
            ...e.style,
            opacity: on ? 1 : 0.14,
            strokeWidth: on ? 2.8 : 1.5,
            transition: "opacity 180ms ease",
          },
        };
      }),
    };
  }, [nodes, edges, selectedNode]);

  const onNodeClick = (_: React.MouseEvent, node: Node<TafsirNodeData>) => {
    const labelOf = (id: string) => {
      const n = nodes.find((x) => x.id === id);
      return n?.data.rawLabel || id;
    };
    const incoming = edges
      .filter((e) => e.target === node.id)
      .map((e) => ({ sourceLabel: labelOf(e.source), relation: String(e.label || "") }));
    const outgoing = edges
      .filter((e) => e.source === node.id)
      .map((e) => ({ targetLabel: labelOf(e.target), relation: String(e.label || "") }));

    let deskripsi = node.data.deskripsi || "";
    if (!deskripsi) {
      if (node.data.type === "Tafsir")
        deskripsi = "Node akar ayat Al-Qur'an berdasarkan Tafsir Tahlili Kemenag RI.";
      else if (lower(node.data.type).includes("topik"))
        deskripsi = `Topik pembahasan (${topic || node.data.rawLabel}) di Neo4j.`;
      else deskripsi = "Konsep yang diekstrak langsung dari Tafsir Tahlili Kemenag RI.";
    }
    setSelectedNode({
      id: node.id,
      label: node.data.rawLabel,
      type: node.data.type || "Konsep",
      deskripsi,
      sharedVerses: node.data.sharedVerses || [],
      incoming,
      outgoing,
    });
  };

  const isV2Graph = useMemo(
    () => rawNodesState.some((n) => ["ayat", "entitas", "bukti"].includes(lower(n.type))),
    [rawNodesState]
  );

  return (
    <div className="space-y-3">
      <GraphLegend relations={distinctRelations} isV2={isV2Graph} />
      <div
        className="rounded-2xl overflow-hidden border border-slate-200/90 relative bg-slate-100/75 shadow-sm dark:bg-gray-950 dark:border-white/10"
        style={{ height }}
      >
        {loading ? (
          <div className="h-full flex items-center justify-center text-slate-500 dark:text-gray-500 gap-2 font-medium">
            <Loader2 size={18} className="animate-spin text-emerald-600 dark:text-emerald-400" />
            Memuat Knowledge Graph dari Neo4j...
          </div>
        ) : error ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-6 text-red-600 dark:text-red-400 gap-2">
            <Network size={28} />
            <p className="font-semibold text-sm">{error}</p>
            <p className="text-xs text-slate-500 dark:text-gray-400">
              Pastikan server FastAPI (<code className="font-mono">uvicorn main:app --reload</code>) dan Neo4j lokal aktif.
            </p>
          </div>
        ) : nodes.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-6 text-slate-500 dark:text-gray-400 gap-2">
            <Network size={28} className="text-slate-400" />
            <p className="font-semibold">Knowledge Graph untuk ayat ini belum tersedia di Neo4j.</p>
          </div>
        ) : (
          <>
            <ReactFlow
              nodes={displayedNodes}
              edges={displayedEdges}
              nodeTypes={NODE_TYPES}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={onNodeClick}
              onPaneClick={() => setSelectedNode(null)}
              nodesConnectable={false}
              fitView
              fitViewOptions={{ padding: 0.22 }}
              minZoom={0.25}
            >
              <Background variant={BackgroundVariant.Dots} color="#cbd5e1" gap={22} size={1.2} />
              <Controls
                showInteractive={false}
                className="!bg-white/95 !border-slate-200 !text-slate-800 !rounded-xl !shadow-sm dark:!bg-gray-900 dark:!border-white/10 dark:!text-white"
              />
              <MiniMap
                className="!bg-white/90 !border-slate-200 !rounded-xl dark:!bg-gray-900 dark:!border-white/10"
                nodeColor={(n) => NODE_THEMES[(n.data as TafsirNodeData)?.type]?.minimap ?? "#059669"}
              />
            </ReactFlow>

            {selectedNode && (
              <div className="absolute top-4 right-4 max-w-sm w-[calc(100%-2rem)] p-5 rounded-2xl bg-white/95 backdrop-blur-xl border border-slate-200 shadow-xl text-slate-900 z-10 dark:bg-gray-900/95 dark:border-white/15 dark:text-white">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 uppercase tracking-wider dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/30">
                    {selectedNode.type}
                  </span>
                  <button
                    onClick={() => setSelectedNode(null)}
                    className="text-slate-500 hover:text-slate-900 text-xs px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 cursor-pointer dark:text-gray-400 dark:hover:text-white dark:bg-white/5 dark:hover:bg-white/10"
                  >
                    ✕ Tutup
                  </button>
                </div>
                <h3 className="text-lg font-bold mb-2 leading-snug">{selectedNode.label}</h3>
                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 leading-relaxed max-h-36 overflow-y-auto mb-3 dark:bg-white/5 dark:border-white/5 dark:text-gray-300">
                  <p className="text-[10px] text-slate-500 dark:text-gray-400 font-bold mb-1 uppercase tracking-wider">
                    Penjelasan dari Tafsir Tahlili:
                  </p>
                  {selectedNode.deskripsi}
                </div>

                {selectedNode.sharedVerses.length > 1 && selectedNode.type !== "Tafsir" && (
                  <div className="mb-3 p-3 rounded-xl bg-indigo-50/70 border border-indigo-200/80 dark:bg-indigo-500/10 dark:border-indigo-500/25">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-indigo-800 dark:text-indigo-300 mb-1.5 flex items-center gap-1">
                      <Link2 size={11} /> Terhubung di {selectedNode.sharedVerses.length} Ayat (Shared Node Neo4j):
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedNode.sharedVerses.map((ref) => {
                        const href = parseRefToHref(ref);
                        return href ? (
                          <Link
                            key={ref}
                            href={href}
                            className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded bg-white text-indigo-700 border border-indigo-200 hover:bg-indigo-600 hover:text-white transition-colors dark:bg-gray-900 dark:text-indigo-300 dark:border-indigo-500/30"
                          >
                            QS. {ref}
                          </Link>
                        ) : (
                          <span key={ref} className="text-[11px] font-mono px-2 py-0.5 rounded bg-white text-indigo-700">
                            {ref}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}

                {(selectedNode.incoming.length > 0 || selectedNode.outgoing.length > 0) && (
                  <div className="space-y-1.5 border-t border-slate-200 dark:border-white/10 pt-3 text-xs max-h-36 overflow-y-auto">
                    <p className="text-[10px] text-slate-500 dark:text-gray-400 font-bold uppercase tracking-wider mb-1">
                      Relasi:
                    </p>
                    {selectedNode.incoming.map((inc, i) => (
                      <div
                        key={`i${i}`}
                        className="flex items-center gap-1.5 bg-slate-50 border border-slate-200/80 px-2.5 py-1.5 rounded-lg text-[11px] dark:bg-white/5 dark:border-transparent"
                      >
                        <span className="text-blue-700 dark:text-blue-400 font-semibold truncate max-w-[100px]">
                          {inc.sourceLabel}
                        </span>
                        <span className="text-slate-400">→</span>
                        <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-800 font-mono text-[10px] font-bold dark:bg-blue-500/20 dark:text-blue-300">
                          {inc.relation}
                        </span>
                        <span className="text-slate-400">→</span>
                        <span className="text-emerald-700 dark:text-emerald-400 font-semibold">Node ini</span>
                      </div>
                    ))}
                    {selectedNode.outgoing.map((o, i) => (
                      <div
                        key={`o${i}`}
                        className="flex items-center gap-1.5 bg-slate-50 border border-slate-200/80 px-2.5 py-1.5 rounded-lg text-[11px] dark:bg-white/5 dark:border-transparent"
                      >
                        <span className="text-emerald-700 dark:text-emerald-400 font-semibold">Node ini</span>
                        <span className="text-slate-400">→</span>
                        <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 font-mono text-[10px] font-bold dark:bg-amber-500/20 dark:text-amber-300">
                          {o.relation}
                        </span>
                        <span className="text-slate-400">→</span>
                        <span className="text-teal-700 dark:text-teal-400 font-semibold truncate max-w-[100px]">
                          {o.targetLabel}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
