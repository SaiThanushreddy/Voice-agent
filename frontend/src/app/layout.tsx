import type { Metadata, Viewport } from "next";
import "./globals.css";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  title: "Synthio Labs — Pharma Voice AI",
  description:
    "Voice-enabled pharmaceutical data assistant. Ask about drug sales analytics, side effects, and clinical information.",
  authors: [{ name: "Synthio Labs" }],
  openGraph: {
    title: "Synthio Labs — Pharma Voice AI",
    description: "Voice-enabled pharmaceutical data assistant",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
