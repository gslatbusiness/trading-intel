"use client";
import { EquityPoint, Metrics } from "@/lib/api";
import { LineChart, Line, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";

type Props = {
  symbol: string;
  metrics?: Metrics;
  equityCurve: EquityPoint[];
  paramsUsed: Record<string, number | boolean>;
  startingCapital: number;
};

function fmt(n: number | undefined, opts?: Intl.NumberFormatOptions) {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toLocaleString(undefined, { maximumFractionDigits: 2, ...opts });
}

export function PerformanceSummary({ symbol, metrics, equityCurve, paramsUsed, startingCapital }: Props) {
  if (!metrics) {
    return (
      <div className="bg-panel rounded-lg border border-border p-4 text-sm text-muted">
        No backtest run yet for {symbol}. Run{" "}
        <code className="font-mono">python -m scripts.run_backtest</code> in the backend.
      </div>
    );
  }
  const data = equityCurve.map((e) => ({ ts: e.ts, eq: e.equity }));
  return (
    <div className="bg-panel rounded-lg border border-border">
      <div className="px-3 py-2 border-b border-border text-xs uppercase tracking-wider text-muted flex justify-between">
        <span>Backtest performance</span>
        <span className="font-mono">
          start ${startingCapital.toLocaleString()} · {metrics.trades} trades
        </span>
      </div>
      <div className="grid grid-cols-3 gap-2 p-3 text-xs">
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Return</div>
          <div
            className={`text-lg font-mono ${
              metrics.return_pct >= 0 ? "text-bull" : "text-bear"
            }`}
          >
            {metrics.return_pct >= 0 ? "+" : ""}
            {fmt(metrics.return_pct)}%
          </div>
        </div>
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Win rate</div>
          <div className="text-lg font-mono">{fmt(metrics.win_rate * 100)}%</div>
        </div>
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Profit factor</div>
          <div className="text-lg font-mono">{fmt(metrics.profit_factor)}</div>
        </div>
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Avg RR</div>
          <div className="text-lg font-mono">{fmt(metrics.avg_rr)}</div>
        </div>
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Max DD</div>
          <div className="text-lg font-mono text-bear">{fmt(metrics.max_drawdown_pct)}%</div>
        </div>
        <div className="bg-panel2 rounded p-2">
          <div className="text-muted">Expectancy</div>
          <div className="text-lg font-mono">${fmt(metrics.expectancy)}</div>
        </div>
      </div>
      <div className="h-44 px-2 pb-2">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 5, right: 8, bottom: 0, left: -20 }}>
            <XAxis dataKey="ts" stroke="#8b97a8" fontSize={10} hide />
            <YAxis stroke="#8b97a8" fontSize={10} domain={["dataMin", "dataMax"]} />
            <Tooltip
              contentStyle={{ background: "#11151c", border: "1px solid #1f2632", fontSize: 12 }}
              labelStyle={{ color: "#8b97a8" }}
              formatter={(v: number) => [`$${v.toFixed(2)}`, "Equity"]}
            />
            <Line
              type="monotone"
              dataKey="eq"
              stroke="#3aa0ff"
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="px-3 pb-3 text-[10px] font-mono text-muted">
        params: {Object.entries(paramsUsed)
          .filter(([k]) => ["delta_mult", "vol_mult", "imb_ratio", "rr", "score_threshold", "session_filter"].includes(k))
          .map(([k, v]) => `${k}=${v}`)
          .join(" · ")}
      </div>
    </div>
  );
}
