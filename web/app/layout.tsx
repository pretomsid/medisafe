import type { Metadata, Viewport } from "next";
import { Hind_Siliguri, Inter, Plus_Jakarta_Sans } from "next/font/google";
import { ToastProvider } from "@/components/ui/toast";
import { LANG_BOOT_SCRIPT, Translator } from "@/components/i18n/translator";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });
const jakarta = Plus_Jakarta_Sans({ variable: "--font-jakarta", subsets: ["latin"], weight: ["500", "600", "700", "800"] });
// Bangla script (the Latin fonts above don't include it)
const bangla = Hind_Siliguri({ variable: "--font-bangla", subsets: ["bengali"], weight: ["400", "500", "600", "700"] });

export const metadata: Metadata = {
  title: { default: "MediSafe: Understand your medicines. Use them safely.", template: "%s · MediSafe" },
  description:
    "Upload a prescription, review the medicines it contains, explore ingredients and prices, compare brands and check potential interactions, all in one place.",
};

export const viewport: Viewport = { themeColor: "#4f5bd5" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${jakarta.variable} ${bangla.variable}`} suppressHydrationWarning>
      <head>
        {/* hides the page for a moment when Bangla is chosen, so English text doesn't flash before it is translated */}
        <script dangerouslySetInnerHTML={{ __html: LANG_BOOT_SCRIPT }} />
      </head>
      <body className="min-h-dvh">
        <Translator />
        <ToastProvider>{children}</ToastProvider>
      </body>
    </html>
  );
}
