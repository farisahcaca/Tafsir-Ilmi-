import type { Metadata } from "next";
import { Geist } from "next/font/google";
import "./globals.css";
import Navbar from "@/components/Navbar";
import { ThemeProvider } from "@/context/ThemeContext";

const geist = Geist({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "TafsirIlmi — Knowledge Graph Terpadu Tafsir Al-Qur'an Kemenag RI (Neo4j)",
  description: "Konstruksi otomatis satu Knowledge Graph terpadu di Neo4j dari Tafsir Tahlili asli Kemenag RI secara umum dengan mekanisme Read-Before-Write.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="id" className="dark" suppressHydrationWarning>
      <body className={`${geist.className} min-h-screen transition-colors duration-200`}>
        <ThemeProvider>
          <Navbar />
          <main className="pt-16">
            {children}
          </main>
        </ThemeProvider>
      </body>
    </html>
  );
}

