export default function Page() {
  return (
    <div className="prose prose-invert max-w-3xl">
      <h1 className="text-2xl font-semibold tracking-tight">Methodology</h1>
      <p className="text-muted">
        This platform is a deterministic statistical research engine. It does not predict price,
        does not use ML, and does not make subjective interpretations. All signals are produced by
        strict formulas applied to candle data.
      </p>

      <h2 className="text-lg font-semibold mt-6">Engines</h2>
      <ul className="list-disc pl-5 space-y-1 text-sm">
        <li>
          <strong>Levels:</strong> Previous Day High/Low, Session H/L (London, NY, Tokyo), Weekly
          H/L, anchored daily VWAP, opening range. No subjective drawing.
        </li>
        <li>
          <strong>Footprint:</strong> Delta spike (|Δ| ≥ k · avg<sub>20</sub>), volume spike (vol ≥
          k · avg<sub>20</sub>), imbalance (ask/bid ≥ r), stacked imbalance (≥3 same-direction
          consecutive imbalances).
        </li>
        <li>
          <strong>Absorption:</strong> Aggressive delta into a level + price fails to close
          beyond.
        </li>
        <li>
          <strong>Breakout:</strong> Close beyond level + delta spike + volume spike + stacked
          imbalance, aligned with direction.
        </li>
        <li>
          <strong>Follow-through:</strong> After breakout candle, price holds beyond level for 2
          bars, retracement ≤ 50%, delta aligned, volume ≥ 70% of breakout candle, no full
          rejection wick.
        </li>
        <li>
          <strong>Scoring:</strong> +3 major level, +2 each for session/Δ/V/stacked imb/compression,
          +1 no news conflict. Threshold ≥ 8.
        </li>
      </ul>

      <h2 className="text-lg font-semibold mt-6">Backtest</h2>
      <ul className="list-disc pl-5 space-y-1 text-sm">
        <li>$10,000 starting capital, 1% risk per trade.</li>
        <li>Spread + slippage paid at entry and exit. Round-trip commission per instrument.</li>
        <li>Stop = N × ATR(14). Take-profit = RR × stop distance.</li>
        <li>One position at a time. Time stop after 24 bars.</li>
        <li>70/30 in-sample/out-of-sample split + walk-forward.</li>
      </ul>

      <h2 className="text-lg font-semibold mt-6">Optimization</h2>
      <p className="text-sm">
        Per-instrument grid search over <code>delta_mult</code>, <code>vol_mult</code>,
        <code> imb_ratio</code>, <code>compression_atr_ratio</code>, and <code>session_filter</code>.
        Selected by a composite score combining profit factor, drawdown control, and expectancy.
        Walk-forward re-fits on rolling 6m windows and validates on the next 2m.
      </p>

      <h2 className="text-lg font-semibold mt-6">Non-negotiable principles</h2>
      <ul className="list-disc pl-5 space-y-1 text-sm">
        <li>No ML, no prediction language.</li>
        <li>No subjective S/R.</li>
        <li>Everything must be measurable and testable.</li>
        <li>Prefer fewer high-quality trades over frequency.</li>
      </ul>
    </div>
  );
}
