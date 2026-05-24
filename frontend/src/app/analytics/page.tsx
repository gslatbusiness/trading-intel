import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

function fmt(n: number | undefined, decimals = 2) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toLocaleString(undefined, { maximumFractionDigits: decimals });
}

export default async function Page() {
  let payload;
  try {
    payload = await api.performance();
  } catch {
    return (
      <div className="text-muted text-sm">
        Performance not available. Run{" "}
        <code className="font-mono">python -m scripts.run_backtest</code> in the backend.
      </div>
    );
  }
  const entries = Object.entries(payload.results);
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Performance Analytics</h1>
        <p className="text-sm text-muted">
          Per-instrument backtest summary. Starting capital ${payload.starting_capital.toLocaleString()} ·
          deterministic engine · spread + slippage + commission modelled.
        </p>
      </div>
      <div className="bg-panel border border-border rounded-lg overflow-x-auto">
        <table className="w-full text-xs font-mono">
          <thead>
            <tr className="text-muted border-b border-border">
              {[
                "Symbol",
                "Trades",
                "WR%",
                "Avg RR",
                "PF",
                "Expectancy $",
                "Max DD%",
                "Return%",
                "Sharpe",
                "Trades / mo",
                "Final $",
              ].map((h) => (
                <th key={h} className="px-3 py-2 text-left">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {entries.map(([sym, r]) => (
              <tr key={sym} className="border-b border-border/40 hover:bg-panel2">
                <td className="px-3 py-2 text-text">
                  <a className="hover:text-accent" href={`/instrument/${sym}`}>
                    {sym}
                  </a>
                </td>
                <td className="px-3 py-2">{r.metrics.trades}</td>
                <td className="px-3 py-2">{fmt(r.metrics.win_rate * 100)}</td>
                <td className="px-3 py-2">{fmt(r.metrics.avg_rr)}</td>
                <td className="px-3 py-2">{fmt(r.metrics.profit_factor)}</td>
                <td className="px-3 py-2">{fmt(r.metrics.expectancy)}</td>
                <td className="px-3 py-2 text-bear">{fmt(r.metrics.max_drawdown_pct)}</td>
                <td className={`px-3 py-2 ${r.metrics.return_pct >= 0 ? "text-bull" : "text-bear"}`}>
                  {fmt(r.metrics.return_pct)}
                </td>
                <td className="px-3 py-2">{fmt(r.metrics.sharpe)}</td>
                <td className="px-3 py-2">{fmt(r.metrics.trade_frequency_per_month)}</td>
                <td className="px-3 py-2">{fmt(r.metrics.final_equity)}</td>
              </tr>
            ))}
            {entries.length === 0 && (
              <tr>
                <td className="px-3 py-4 text-muted" colSpan={11}>
                  No backtest results yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
