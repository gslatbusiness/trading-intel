import { api } from "@/lib/api";
import ChartModule from "@/components/ChartModule";
import { FootprintPanel } from "@/components/FootprintPanel";
import { ScorePanel } from "@/components/ScorePanel";
import { LevelsList } from "@/components/LevelsList";
import { PerformanceSummary } from "@/components/PerformanceSummary";

export const dynamic = "force-dynamic";

export default async function Page({ params }: { params: { symbol: string } }) {
  const symbol = params.symbol.toUpperCase();
  const [signal, chart, foot, perf] = await Promise.all([
    api.signal(symbol),
    api.chart(symbol, 400),
    api.footprint(symbol, 80),
    api.performanceOne(symbol).catch(() => ({ metrics: undefined, trades: [], equity_curve: [], params_used: {} })),
  ]);

  const direction =
    signal.direction === 1 ? "LONG" : signal.direction === -1 ? "SHORT" : "—";
  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <div className="text-sm text-muted">{signal.display_name}</div>
          <h1 className="text-2xl font-mono font-semibold">{signal.symbol}</h1>
        </div>
        <div className="text-right">
          <div className="text-3xl font-mono">{signal.price.toFixed(5)}</div>
          <div className="text-xs text-muted">{new Date(signal.ts).toLocaleString()}</div>
        </div>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <div className="col-span-12 xl:col-span-9 bg-panel rounded-lg border border-border">
          <div className="px-3 py-2 border-b border-border text-xs uppercase tracking-wider text-muted flex justify-between">
            <span>Chart</span>
            <span className="font-mono">
              {chart.candles.length} bars · setup {signal.setup} · direction {direction}
            </span>
          </div>
          <ChartModule candles={chart.candles} levels={chart.levels} />
        </div>
        <div className="col-span-12 xl:col-span-3 space-y-4">
          <ScorePanel signal={signal} />
          <LevelsList levels={signal.levels} price={signal.price} />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <div className="col-span-12 xl:col-span-6">
          <FootprintPanel rows={foot.rows} />
        </div>
        <div className="col-span-12 xl:col-span-6">
          <PerformanceSummary
            symbol={symbol}
            metrics={perf.metrics}
            equityCurve={perf.equity_curve}
            paramsUsed={perf.params_used}
            startingCapital={10000}
          />
        </div>
      </div>
    </div>
  );
}
