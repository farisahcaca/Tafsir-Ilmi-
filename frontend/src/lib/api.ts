/**
 * API Client untuk FastAPI Backend berbasis Neo4j Knowledge Graph Terpadu.
 * Menggantikan pembacaan langsung tabel nodes/edges Supabase di frontend.
 */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export type Neo4jStats = {
  total_verses: number;
  total_topics: number;
  total_concepts: number;
  shared_concepts: number;
  total_edges: number;
  relation_types: string[];
};

export type TopicItem = {
  id: string;
  name: string;
  description: string;
  ayat_count: number;
};

export type AyatSummary = {
  id: string;
  ref: string;
  surah_number: number;
  ayah_number: number;
  ayah_end?: number | null;
  surah_name: string;
  source: string;
  arab: string;
  translation: string;
  tafsir_ringkas?: string;
  main_object?: string | null;
  reference_topic?: string | null;
  topic: string;
  topics_list: string[];
  linked_to_existing_graph?: boolean;
  edge_count?: number;
};

export type GraphNodeItem = {
  id: string;
  label: string;
  type: "Tafsir" | "Topik" | "Objek Utama" | "Konsep" | string;
  deskripsi: string;
  shared_verses?: string[];
  ref?: string;
  surah_number?: number;
  ayah_number?: number;
  ayah_end?: number | null;
  surah_name?: string;
  translation?: string;
  main_object?: string;
  topic_group?: string;
};

export type GraphEdgeItem = {
  id: string;
  source_node_id: string;
  target_node_id: string;
  relation: string;
  verse_refs?: string[];
};

export type RelatedVerseItem = {
  ref: string;
  surah_number: number;
  ayah_number: number;
  ayah_end?: number | null;
  surah_name: string;
  main_object?: string | null;
  shared_topics: string[];
  shared_concepts: string[];
};

export type VerseRangeItem = {
  ayah_number: number;
  arab: string;
  transliteration: string;
  translation: string;
};

export type AyatDetail = {
  id: string;
  ref: string;
  label: string;
  surah_number: number;
  ayah_number: number;
  ayah_end?: number | null;
  surah_name: string;
  arab: string;
  transliteration: string;
  translation: string;
  tafsir_ringkas: string;
  tafsir_tahlili: string;
  main_object?: string | null;
  reference_topic?: string | null;
  topics: { name: string; description: string };
  topics_list: { name: string; description: string }[];
  verses_range?: VerseRangeItem[];
  graph: {
    nodes: GraphNodeItem[];
    edges: GraphEdgeItem[];
  };
  related_verses: RelatedVerseItem[];
  thematic_paths: string[];
};

export type GlobalGraphResponse = {
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  stats: {
    total_verses: number;
    total_topics: number;
    total_concepts: number;
    shared_concepts_count: number;
    total_edges: number;
    distinct_relations: string[];
  };
};

export type ExtractPayload = {
  tafsir_tahlili: string;
  surah_number?: number | null;
  ayah_number?: number | null;
  ayah_end?: number | null;
  surah_name?: string | null;
  tafsir_ringkas?: string | null;
  save_to_neo4j?: boolean;
};

export type ExtractResponse = {
  extracted: {
    topic: string;
    topics: string[];
    main_object: string | null;
    existing_nodes_reused: string[];
    verse_info?: {
      surah_number?: number;
      surah_name?: string;
      ayah_number?: number;
      ayah_end?: number | null;
      label?: string;
      terjemahan?: string;
    } | null;
    nodes: { label: string; type: string; deskripsi: string }[];
    edges: { source_node: string; target_node: string; relation: string }[];
  };
  read_before_write_context: {
    existing_topics_count: number;
    existing_concepts_count: number;
  };
  saved_to_neo4j: boolean;
  neo4j_result: {
    ref: string;
    linked_existing_topics: string[];
    linked_existing_concepts: string[];
    new_concepts_created: string[];
    relations_used: string[];
  } | null;
};

async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function fetchStats(): Promise<Neo4jStats> {
  return apiGet<Neo4jStats>("/api/stats");
}

export function fetchTopics(): Promise<TopicItem[]> {
  return apiGet<TopicItem[]>("/api/topics");
}

export function fetchAyatList(topik?: string, q?: string): Promise<AyatSummary[]> {
  const params = new URLSearchParams();
  if (topik && topik !== "all") params.set("topik", topik);
  if (q && q.trim()) params.set("q", q.trim());
  const qs = params.toString();
  return apiGet<AyatSummary[]>(`/api/ayat${qs ? `?${qs}` : ""}`);
}

export function fetchAyatDetail(surah: number, ayat: number): Promise<AyatDetail> {
  return apiGet<AyatDetail>(`/api/ayat/${surah}/${ayat}`);
}

export function fetchGlobalGraph(
  topik?: string,
  includeConcepts = true
): Promise<GlobalGraphResponse> {
  const params = new URLSearchParams();
  if (topik && topik !== "all") params.set("topik", topik);
  params.set("include_concepts", String(includeConcepts));
  return apiGet<GlobalGraphResponse>(`/api/graph/global?${params.toString()}`);
}

export async function extractTafsirLive(payload: ExtractPayload): Promise<ExtractResponse> {
  const res = await fetch(`${API_BASE}/api/extract`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<ExtractResponse>;
}

export function ayatHref(a: { surah_number: number; ayah_number: number }): string {
  return `/eksplorasi/${a.surah_number}/${a.ayah_number}`;
}

export function formatAyahLabel(a: {
  surah_name: string;
  ayah_number: number;
  ayah_end?: number | null;
}): string {
  if (a.ayah_end && a.ayah_end > a.ayah_number) {
    return `QS. ${a.surah_name}: ${a.ayah_number}-${a.ayah_end}`;
  }
  return `QS. ${a.surah_name}: ${a.ayah_number}`;
}
