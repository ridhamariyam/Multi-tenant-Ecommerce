import type { Metadata } from "next";
import { Bricolage_Grotesque, Hanken_Grotesk } from "next/font/google";
import "../index.css";
import "../screens/admin.css";
import "../screens/ecommee-theme.css";
import "../screens/simple.css";

export const metadata: Metadata = {
  title: "Ecommee dashboard",
  description: "Run your Ecommee store",
};

/* The Ecommee website's type, for log in and sign up (features/ecommee-auth): self-hosted by next/font. */
const display = Bricolage_Grotesque({ subsets: ["latin"], weight: ["600", "800"], variable: "--e-font-display", display: "swap" });
const body = Hanken_Grotesk({ subsets: ["latin"], weight: ["400", "500", "700"], variable: "--e-font-body", display: "swap" });

export const viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${display.variable} ${body.variable}`}>
      <body>{children}</body>
    </html>
  );
}
