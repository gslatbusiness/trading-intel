import "./globals.css";
import Link from "next/link";
import { ReactNode } from "react";

export const metadata = {
  title: "Trading Intelligence Platform",
  description:
    "Statistical research engine — HOLD/BREAK/WAIT signals from order-flow logic, structured levels, and macro context. Not an auto-trader.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="min-h-screen flex flex-col">
          <header className="border-b border-border bg-panel px-6 py-3 flex items-center gap-6">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-md bg-accent/20 border border-accent/40 grid place-items-center text-accent font-mono">
                TI
              </div>
              <div>
                <div className="font-semibold tracking-tight">Trading Intelligence</div>
                <div className="text-xs text-muted -mt-0.5">
                  Research engine — not an auto-trader · deterministic rules · statistical edge
                </div>
              </div>
            </div>
            <nav className="ml-6 flex gap-4 text-sm">
              <Link className="hover:text-accent" href="/">
                Dashboard
              </Link>
              <Link className="hover:text-accent" href="/analytics">
                Analytics
              </Link>
              <Link className="hover:text-accent" href="/calendar">
                Calendar
              </Link>
              <Link className="hover:text-accent" href="/methodology">
                Methodology
              </Link>
            </nav>
            <div className="ml-auto text-xs text-muted">v0.1.0</div>
          </header>
          <main className="flex-1 px-6 py-5">{children}</main>
          <footer className="border-t border-border bg-panel px-6 py-2 text-xs text-muted">
            HOLD / BREAK / WAIT signals are deterministic outputs of the scoring engine. No
            predictions. No ML.
          </footer>
        </div>
      </body>
    </html>
  );
}
