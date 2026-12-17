import { createClient } from '@supabase/supabase-js'

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL!
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!

export const supabase = createClient(supabaseUrl, supabaseAnonKey)

// Types
export type Topic = {
  id: string
  name: string
  description: string | null
  created_at: string
}

/** Satu ayat kauniyah (tabel `tafsir`) beserta rincian tafsirnya */
export type Ayat = {
  id: string
  surah_number: number
  ayah_number: number
  surah_name: string
  arab: string | null
  transliteration: string | null
  translation: string | null
  content: string              // Tafsir Ilmi (penjelasan fenomena alam)
  tafsir_ringkas: string | null
  tafsir_tahlili: string | null
  main_object: string | null
  source: string | null
  topic_id: string | null
  created_at: string
  topics?: Pick<Topic, 'name' | 'description'> | null
}

/** Kolom ringan untuk daftar eksplorasi */
export const AYAT_LIST_COLUMNS =
  'id, surah_number, ayah_number, surah_name, arab, translation, content, main_object, source, topic_id, created_at, topics(name, description)'

export type GraphNode = {
  id: string
  tafsir_id: string
  label: string
  type: string | null
  deskripsi: string | null
  created_at: string
}

export type GraphEdge = {
  id: string
  tafsir_id: string
  source_node_id: string
  target_node_id: string
  relation: string
  created_at: string
}

/** Supabase bisa mengembalikan relasi sebagai objek atau array; normalkan jadi objek */
export function topicOf(a: { topics?: unknown }): { name: string; description: string | null } | null {
  const t = a.topics as { name: string; description: string | null } | { name: string; description: string | null }[] | null | undefined
  if (!t) return null
  return Array.isArray(t) ? t[0] ?? null : t
}

export function ayatHref(a: { surah_number: number; ayah_number: number }) {
  return `/eksplorasi/${a.surah_number}/${a.ayah_number}`
}
