import { api, Signal, InstrumentMeta } from "@/lib/api";
import { SignalCard } from "@/components/SignalCard";

export const dynamic = "force-dynamic";

async function loadAll() {
  const instruments: InstrumentMeta[] = await api.instruments();
  const signals = await Promise.all(
    instruments.map(async (i) => {
      try {
        return await api.signal(i.symbol);
      } catch {
        return null;
      }
    })
  );
  return { instruments, signals: signals.filter((s): s is Signal => s !== null) };
}

function Banner({ instruments }: { instruments: InstrumentMeta[] }) {
  const synthetic = instruments.filter((i) => i.freshness.source === "synthetic");
  if (synthetic.length === 0) return null;
  return (
    <div className="mb-4 border border-warn/40 bg-warn/10 text-warn px-3 py-2 rounded text-xs">
      <strong>Data note:</strong> {synthetic.length} instrument
      {synthetic.length === 1 ? "" : "s"} are running on{" "}
      <span className="font-mono">synthetic OHLCV</span> because the live data provider was
      unreachable from this environment. The engines, scoring, backtest, and optimisation are fully
      functional — swap the data layer (`backend/app/data/ingest.py`) for your preferred feed to get
      live results. Affected: {synthetic.map((s) => s.symbol).join(", ")}.
    </div>
  );
}

function GroupedSignals({ signals }: { signals: Signal[] }) {
  const groups: Record<string, Signal[]> = {};
  for (const s of signals) {
    const cls = (s as Signal & { asset_class?: string }).asset_class ?? "all";
    groups[cls] = groups[cls] ?? [];
    groups[cls].push(s);
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
      {signals.map((s) => (
        <SignalCard key={s.symbol} signal={s} />
      ))}
    </div>
  );
}

export default async function Page() {
  let instruments: InstrumentMeta[] = [];
  let signals: Signal[] = [];
  try {
    const data = await loadAll();
    instruments = data.instruments;
    signals = data.signals;
  } catch (e) {
    // surface to UI
  }

  return (
    <div>
      <div className="flex items-end justify-between mb-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Signal Dashboard</h1>
          <p className="text-sm text-muted">
            HOLD / BREAK / WAIT signals scored against the deterministic engine. Click an instrument
            for chart, footprint, and per-trade performance.
          </p>
        </div>
        <div className="text-xs text-muted">
          {instruments.length} instruments · {signals.filter((s) => s.setup !== "WAIT").length} active
          setups
        </div>
      </div>
      <Banner instruments={instruments} />
      {signals.length === 0 ? (
        <div className="text-muted text-sm">
          Backend not reachable at <code className="font-mono">{process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}</code>. Start the FastAPI server with{" "}
          <code className="font-mono">uvicorn app.main:app --reload</code> in the{" "}
          <code className="font-mono">backend/</code> directory.
        </div>
      ) : (
        <GroupedSignals signals={signals} />
      )}
    </div>
  );
}
