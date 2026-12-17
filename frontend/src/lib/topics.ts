import {
  CloudRain,
  Droplets,
  Orbit,
  Mountain,
  Waves,
  Leaf,
  Dna,
  Scale,
  HeartHandshake,
  BookOpenCheck,
  Sparkles,
  type LucideIcon,
} from "lucide-react";

export type TopicMeta = {
  icon: LucideIcon;
  badge: string;
  hex: string;
  desc: string;
};

export const TOPIC_META: Record<string, TopicMeta> = {
  Astronomi: {
    icon: Orbit,
    badge: "bg-indigo-50 text-indigo-800 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
    hex: "#4f46e5",
    desc: "Matahari, bulan, bintang, orbit benda langit, dan penciptaan alam semesta.",
  },
  Meteorologi: {
    icon: CloudRain,
    badge: "bg-blue-50 text-blue-800 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30",
    hex: "#2563eb",
    desc: "Angin, awan, hujan, kilat, guntur, dan dinamika atmosfer.",
  },
  Hidrologi: {
    icon: Droplets,
    badge: "bg-cyan-50 text-cyan-800 border-cyan-200 dark:bg-cyan-500/15 dark:text-cyan-300 dark:border-cyan-500/30",
    hex: "#0891b2",
    desc: "Siklus air, air hujan, air tanah, mata air, dan sumber kehidupan.",
  },
  Geologi: {
    icon: Mountain,
    badge: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
    hex: "#d97706",
    desc: "Gunung, hamparan bumi, lempeng kerak bumi, gempa, dan mineral.",
  },
  Oseanografi: {
    icon: Waves,
    badge: "bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-500/15 dark:text-teal-300 dark:border-teal-500/30",
    hex: "#0d9488",
    desc: "Lautan, arus laut, gelombang dalam, dan batas pemisah dua lautan.",
  },
  Biologi: {
    icon: Dna,
    badge: "bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30",
    hex: "#e11d48",
    desc: "Makhluk hidup, penciptaan manusia, hewan, dan keteraturan sistem biologis.",
  },
  Botani: {
    icon: Leaf,
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
    hex: "#059669",
    desc: "Tumbuhan, fotosintesis, biji-bijian, dan pertumbuhan buah-buahan.",
  },
  "Hukum Waris": {
    icon: Scale,
    badge: "bg-violet-50 text-violet-800 border-violet-200 dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-500/30",
    hex: "#7c3aed",
    desc: "Ketentuan pembagian harta warisan (faraidh) dan hak ahli waris dalam Al-Qur'an.",
  },
  Akhlak: {
    icon: HeartHandshake,
    badge: "bg-pink-50 text-pink-800 border-pink-200 dark:bg-pink-500/15 dark:text-pink-300 dark:border-pink-500/30",
    hex: "#db2777",
    desc: "Etika, perilaku mulia, dan hubungan sosial manusia dalam Al-Qur'an.",
  },
  Akidah: {
    icon: BookOpenCheck,
    badge: "bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-500/15 dark:text-sky-300 dark:border-sky-500/30",
    hex: "#0284c7",
    desc: "Tauhid, kekuasaan Allah, dan keimanan dalam Al-Qur'an.",
  },
};

const DYNAMIC_PALETTE: { badge: string; hex: string }[] = [
  {
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
    hex: "#059669",
  },
  {
    badge: "bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-500/15 dark:text-sky-300 dark:border-sky-500/30",
    hex: "#0284c7",
  },
  {
    badge: "bg-purple-50 text-purple-800 border-purple-200 dark:bg-purple-500/15 dark:text-purple-300 dark:border-purple-500/30",
    hex: "#7c3aed",
  },
  {
    badge: "bg-orange-50 text-orange-800 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30",
    hex: "#ea580c",
  },
  {
    badge: "bg-fuchsia-50 text-fuchsia-800 border-fuchsia-200 dark:bg-fuchsia-500/15 dark:text-fuchsia-300 dark:border-fuchsia-500/30",
    hex: "#c026d3",
  },
];

function hashIndex(text: string, mod: number): number {
  let h = 0;
  for (let i = 0; i < text.length; i++) {
    h = (h * 31 + text.charCodeAt(i)) >>> 0;
  }
  return h % mod;
}

export function topicMeta(name?: string | null): TopicMeta {
  if (!name) {
    return {
      icon: Sparkles,
      badge: "bg-slate-100 text-slate-800 border-slate-200 dark:bg-gray-500/15 dark:text-gray-300 dark:border-gray-500/30",
      hex: "#64748b",
      desc: "Topik pembahasan tafsir Al-Qur'an.",
    };
  }
  if (TOPIC_META[name]) return TOPIC_META[name];
  const lowerKey = name.toLowerCase();
  const matchedKey = Object.keys(TOPIC_META).find((k) => k.toLowerCase() === lowerKey);
  if (matchedKey) return TOPIC_META[matchedKey];

  const picked = DYNAMIC_PALETTE[hashIndex(lowerKey, DYNAMIC_PALETTE.length)];
  return {
    icon: Sparkles,
    badge: picked.badge,
    hex: picked.hex,
    desc: `Kajian tematik tafsir Al-Qur'an dalam bidang ${name}.`,
  };
}
