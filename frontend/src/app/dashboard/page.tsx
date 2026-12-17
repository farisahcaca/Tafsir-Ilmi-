import { redirect } from "next/navigation";

/**
 * Halaman /dashboard sekarang redirect ke /eksplorasi.
 * Menu "Dashboard" sudah dihapus dari Navbar, tapi jika ada
 * bookmark lama, pengguna tetap diarahkan ke halaman yang benar.
 */
export default function DashboardRedirect() {
  redirect("/eksplorasi");
}
