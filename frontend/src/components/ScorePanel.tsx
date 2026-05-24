"use client";
import { Signal } from "@/lib/api";

const FEATURES: { key: keyof Signal["components"]; label: string }[] = [
  { key: "level_is_major", label: "Major level (PDH/PDL)" },
  { key: "delta_spike", label: "Delta spike" },
  { key: "vol_spike", label: "Volume spike" },
  { key: "stacked_imb", label: "Imbalance stack" },
  { key: "compression", label: "Compression" },
  { key: "breakout_up", label: "Breakout ↑" },
  { key: "breakout_dn", label: "Breakout ↓" },
  { key: "absorption_up", label: "Absorption R" },
  { key: "absorption_dn", label: "Absorption S" },
  { key: "follow_through_up", label: "Follow-through ↑" },
  { key: "follow_through_dn", label: "Follow-through ↓" },
];

export function ScorePanel({ signal }: { signal: Signal }) {
  return (
    <div className="bg-panel rounded-lg border border-border">
      <div className="px-3 py-2 border-b border-border text-xs uppercase tracking-wider text-muted flex justify-between">
        <span>Score breakdown</span>
        <span>
          {signal.score}/{signal.threshold}
        </span>
      </div>
      <div className="px-3 py-2 text-xs grid grid-cols-2 gap-x-4 gap-y-1">
        {FEATURES.map(({ key, label }) => {
          const v = signal.components[key];
          const active = typeof v === "boolean" ? v : Boolean(v);
          return (
            <div
              key={String(key)}
              className={`flex justify-between border-b border-border/40 pb-0.5 ${
                active ? "text-text" : "text-muted/60"
              }`}
            >
              <span>{label}</span>
              <span>{active ? "✓" : "—"}</span>
            </div>
          );
        })}
        <div className="flex justify-between border-b border-border/40 pb-0.5 col-span-2 mt-1">
          <span>Nearest level</span>
          <span className="font-mono">
            {signal.components.level_name || "—"}{" "}
            {signal.components.level_value
              ? `(${signal.components.level_value.toFixed(5)})`
              : ""}
          </span>
        </div>
      </div>
    </div>
  );
}
