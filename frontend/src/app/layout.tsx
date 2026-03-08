import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "EvacSim — Real-Time Stadium Evacuation Simulator",
  description: "AI-powered digital twin for FIFA World Cup stadium crowd evacuation simulation using Gemini-powered responder agents.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <head>
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
        <meta name="theme-color" content="#020617" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="bg-slate-950 text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
