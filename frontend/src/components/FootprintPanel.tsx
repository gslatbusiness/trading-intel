"use client";
import { FootprintRow } from "@/lib/api";

export function FootprintPanel({ rows }: { rows: FootprintRow[] }) {
  if (rows.length === 0) {
    return <div className="text-muted text-sm">No footprint data.</div>;
  }
  const maxAbs = Math.max(...rows.map((r) => Math.max(Math.abs(r.delta), 1e-9)));
  return (
    <div className="bg-panel rounded-lg border border-border overflow-hidden">
      <div className="px-3 py-2 border-b border-border text-xs uppercase tracking-wider text-muted flex justify-between">
        <span>Footprint</span>
        <span>delta · ask · bid · flags</span>
      </div>
      <div className="max-h-[500px] overflow-y-auto font-mono text-xs">
        {rows.slice().reverse().map((r) => {
          const pos = r.delta > 0;
          const w = (Math.abs(r.delta) / maxAbs) * 100;
          return (
            <div
              key={r.ts}
              className="px-3 py-1 border-b border-border flex items-center gap-2 hover:bg-panel2"
            >
              <div className="w-32 text-muted shrink-0">{new Date(r.ts).toISOString().slice(5, 16).replace("T", " ")}</div>
              <div className="relative w-32 h-3 bg-panel2 rounded-sm shrink-0 overflow-hidden">
                <div className="absolute left-1/2 top-0 bottom-0 w-px bg-border" />
                <div
                  className={`absolute top-0 bottom-0 ${pos ? "left-1/2 bg-bull" : "right-1/2 bg-bear"}`}
                  style={{ width: `${w / 2}%` }}
                />
              </div>
              <div className={`w-20 text-right ${pos ? "text-bull" : "text-bear"}`}>
                {r.delta.toFixed(0)}
              </div>
              <div className="w-20 text-right text-muted">{r.ask_vol.toFixed(0)}</div>
              <div className="w-20 text-right text-muted">{r.bid_vol.toFixed(0)}</div>
              <div className="flex gap-1 ml-auto">
                {r.delta_spike && <span className="px-1 rounded bg-accent/20 text-accent">Δ</span>}
                {r.vol_spike && <span className="px-1 rounded bg-accent/20 text-accent">V</span>}
                {r.imbalance && <span className="px-1 rounded bg-warn/20 text-warn">Imb</span>}
                {r.stacked_imb && <span className="px-1 rounded bg-warn/30 text-warn">Stk</span>}
                {r.absorption_up && <span className="px-1 rounded bg-bear/20 text-bear">Abs↑</span>}
                {r.absorption_dn && <span className="px-1 rounded bg-bull/20 text-bull">Abs↓</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
