import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_APP_URL ?? "http://localhost:3000"),
  title: "SignalForge — AI Lead Intelligence",
  description:
    "Find, enrich, qualify, and personalize B2B outreach in one auditable AI pipeline.",
  openGraph: {
    title: "SignalForge — AI Lead Intelligence",
    description: "AI lead intelligence, end to end.",
    type: "website",
    images: [{ url: "/og.png", width: 1731, height: 909, alt: "SignalForge AI lead intelligence pipeline" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "SignalForge — AI Lead Intelligence",
    description: "AI lead intelligence, end to end.",
    images: ["/og.png"],
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-background text-foreground antialiased">
        {children}
      </body>
    </html>
  );
}
