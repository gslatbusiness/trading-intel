"use client";
import Link from "next/link";
import { Signal } from "@/lib/api";

function setupClasses(setup: string) {
  if (setup === "BREAK") return "bg-bull/15 text-bull border-bull/40";
  if (setup === "HOLD") return "bg-warn/15 text-warn border-warn/40";
  return "bg-panel2 text-muted border-border";
}

export function SignalCard({ signal }: { signal: Signal }) {
  const direction =
    signal.direction === 1 ? "LONG" : signal.direction === -1 ? "SHORT" : "—";
  const dirColor =
    signal.direction === 1 ? "text-bull" : signal.direction === -1 ? "text-bear" : "text-muted";
  return (
    <Link
      href={`/instrument/${signal.symbol}`}
      className="block bg-panel border border-border rounded-lg p-4 hover:border-accent/60 transition"
    >
      <div className="flex items-baseline justify-between">
        <div>
          <div className="text-sm text-muted">{signal.display_name}</div>
          <div className="text-xl font-mono font-semibold">{signal.symbol}</div>
        </div>
        <div className="text-right">
          <div className={`px-2 py-0.5 inline-block text-xs rounded border ${setupClasses(signal.setup)}`}>
            {signal.setup}
          </div>
          <div className={`text-xs mt-1 ${dirColor} font-mono`}>{direction}</div>
        </div>
      </div>
      <div className="mt-3 flex items-end justify-between">
        <div>
          <div className="text-3xl font-mono tabular-nums tracking-tight">
            {signal.price.toLocaleString(undefined, { maximumFractionDigits: 5 })}
          </div>
          <div className="text-xs text-muted">last bar · {new Date(signal.ts).toLocaleString()}</div>
        </div>
        <div className="text-right">
          <div className="text-2xl font-mono">
            {signal.score}
            <span className="text-muted text-base">/{signal.threshold}</span>
          </div>
          <div className="text-xs text-muted">score</div>
        </div>
      </div>
      <div className="mt-3 text-xs text-muted leading-snug">{signal.reason}</div>
      {signal.macro.news_window && (
        <div className="mt-2 inline-block text-[10px] px-2 py-0.5 rounded border border-warn/50 text-warn">
          NEWS WINDOW
        </div>
      )}
    </Link>
  );
}
