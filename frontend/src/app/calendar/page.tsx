import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

const IMPACT_CLASSES: Record<string, string> = {
  high: "bg-bear/15 text-bear border-bear/40",
  medium: "bg-warn/15 text-warn border-warn/40",
  low: "bg-panel2 text-muted border-border",
};

export default async function Page() {
  let events: { ts: string; currency: string; name: string; impact: string }[] = [];
  try {
    events = (await api.calendar(80)).events;
  } catch {
    /* fallthrough */
  }
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Macro Calendar</h1>
        <p className="text-sm text-muted">
          Used purely as a <strong>bias filter</strong>. Setups near high-impact events lose the
          <em>no-news-conflict</em> point in scoring.
        </p>
      </div>
      <div className="bg-panel border border-border rounded-lg overflow-hidden">
        {events.length === 0 && (
          <div className="px-3 py-4 text-muted text-sm">No upcoming events.</div>
        )}
        {events.map((e, i) => {
          const dt = new Date(e.ts);
          const countdown = Math.round((dt.getTime() - Date.now()) / 3_600_000);
          return (
            <div
              key={`${e.ts}-${i}`}
              className="px-3 py-2 border-b border-border/40 flex items-center gap-3 text-sm"
            >
              <div className="w-44 font-mono text-muted">{dt.toLocaleString()}</div>
              <div
                className={`px-2 py-0.5 text-[10px] uppercase rounded border ${
                  IMPACT_CLASSES[e.impact] ?? IMPACT_CLASSES.low
                }`}
              >
                {e.impact}
              </div>
              <div className="font-mono w-12">{e.currency}</div>
              <div className="flex-1">{e.name}</div>
              <div className="text-xs text-muted">
                {countdown >= 0 ? `in ${countdown}h` : `${-countdown}h ago`}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
