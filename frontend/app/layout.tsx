import type { Metadata, Viewport } from "next";
import { Anuphan, Barlow_Condensed, Sarabun } from "next/font/google";
import "leaflet/dist/leaflet.css";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

const anuphan = Anuphan({ variable: "--font-anuphan", subsets: ["thai", "latin"], weight: ["400", "500", "600", "700"] });
const sarabun = Sarabun({ variable: "--font-sarabun", subsets: ["thai", "latin"], weight: ["400", "600"] });
const barlow = Barlow_Condensed({ variable: "--font-barlow", subsets: ["latin"], weight: ["500", "700", "800"] });

export const metadata: Metadata = {
  title: "ปฏิทินเมือง",
  description: "AI อ่านประกาศหน่วยงานกรุงเทพฯ แล้ววางสิ่งที่บ้านคุณต้องทำลงปฏิทิน",
};

export const viewport: Viewport = {
  themeColor: "#d21f26",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="th" className={`${anuphan.variable} ${sarabun.variable} ${barlow.variable} h-full antialiased`}>
      <body className="min-h-full">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
