export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function getJSON<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status} ${path}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export type InstrumentMeta = {
  symbol: string;
  display_name: string;
  asset_class: string;
  sessions: string[];
  freshness: {
    cached: boolean;
    rows: number;
    first: string;
    last: string;
    source: string;
  };
};

export type Signal = {
  symbol: string;
  display_name: string;
  ts: string;
  price: number;
  setup: string;
  direction: number;
  score: number;
  threshold: number;
  reason: string;
  components: {
    delta_spike: boolean;
    vol_spike: boolean;
    stacked_imb: boolean;
    compression: boolean;
    breakout_up: boolean;
    breakout_dn: boolean;
    absorption_up: boolean;
    absorption_dn: boolean;
    follow_through_up: boolean;
    follow_through_dn: boolean;
    level_is_major: boolean;
    level_name: string;
    level_value: number | null;
  };
  macro: { bias_score: number; news_window: boolean };
  levels: Record<string, number | null>;
  params: Record<string, number | boolean>;
};

export type ChartPoint = {
  ts: string;
  o: number;
  h: number;
  l: number;
  c: number;
  v: number;
  delta: number;
  setup: string;
  direction: number;
  score: number;
  absorption_up: boolean;
  absorption_dn: boolean;
  breakout_up: boolean;
  breakout_dn: boolean;
};

export type ChartPayload = { symbol: string; candles: ChartPoint[]; levels: Record<string, number | null> };

export type FootprintRow = {
  ts: string;
  delta: number;
  ask_vol: number;
  bid_vol: number;
  delta_spike: boolean;
  vol_spike: boolean;
  imbalance: boolean;
  stacked_imb: boolean;
  absorption_up: boolean;
  absorption_dn: boolean;
};

export type CalendarEvent = {
  ts: string;
  currency: string;
  name: string;
  impact: string;
  forecast: number | null;
  actual: number | null;
  previous: number | null;
};

export type Metrics = {
  trades: number;
  wins: number;
  losses: number;
  win_rate: number;
  avg_rr: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  expectancy: number;
  max_drawdown: number;
  max_drawdown_pct: number;
  final_equity: number;
  return_pct: number;
  sharpe: number;
  trade_frequency_per_month: number;
};

export type Trade = {
  entry_ts: string;
  exit_ts: string;
  direction: number;
  setup: string;
  score: number;
  entry: number;
  exit: number;
  stop: number;
  take: number;
  units: number;
  pnl: number;
  pnl_pct: number;
  bars_held: number;
  outcome: string;
};

export type EquityPoint = { ts: string; equity: number };

export type PerformancePayload = {
  results: Record<string, { metrics: Metrics; trades: Trade[]; equity_curve: EquityPoint[]; params_used: Record<string, number | boolean> }>;
  starting_capital: number;
};

export const api = {
  instruments: () => getJSON<InstrumentMeta[]>("/api/instruments"),
  signal: (symbol: string) => getJSON<Signal>(`/api/signal/${symbol}`),
  chart: (symbol: string, bars = 300) => getJSON<ChartPayload>(`/api/chart/${symbol}?bars=${bars}`),
  footprint: (symbol: string, bars = 60) => getJSON<{ symbol: string; rows: FootprintRow[] }>(`/api/footprint/${symbol}?bars=${bars}`),
  calendar: (limit = 50) => getJSON<{ events: CalendarEvent[] }>(`/api/calendar?limit=${limit}`),
  performance: () => getJSON<PerformancePayload>("/api/performance"),
  performanceOne: (symbol: string) => getJSON<{ metrics: Metrics; trades: Trade[]; equity_curve: EquityPoint[]; params_used: Record<string, number | boolean> }>(`/api/performance/${symbol}`),
  optimization: (symbol: string) => getJSON<Record<string, unknown>>(`/api/optimization/${symbol}`),
};
