import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Game Data Lab",
  description: "Synthetic game data generator and read API studio (Local)",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
