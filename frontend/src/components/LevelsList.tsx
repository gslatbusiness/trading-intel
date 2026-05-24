"use client";

export function LevelsList({ levels, price }: { levels: Record<string, number | null>; price: number }) {
  const entries = Object.entries(levels)
    .filter(([, v]) => v != null && !Number.isNaN(v))
    .map(([k, v]) => ({ name: k.toUpperCase(), value: v as number }))
    .sort((a, b) => b.value - a.value);

  return (
    <div className="bg-panel rounded-lg border border-border">
      <div className="px-3 py-2 border-b border-border text-xs uppercase tracking-wider text-muted">
        Levels
      </div>
      <div className="px-3 py-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs font-mono">
        {entries.map((e) => {
          const dist = ((e.value - price) / price) * 100;
          return (
            <div key={e.name} className="flex justify-between border-b border-border/40 pb-0.5">
              <span className="text-muted">{e.name}</span>
              <span className="tabular-nums">{e.value.toFixed(5)}</span>
              <span
                className={`w-12 text-right ${
                  dist > 0 ? "text-bull" : "text-bear"
                }`}
              >
                {dist > 0 ? "+" : ""}
                {dist.toFixed(2)}%
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
