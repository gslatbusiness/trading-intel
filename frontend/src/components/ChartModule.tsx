"use client";
import { useEffect, useRef } from "react";
import {
  CrosshairMode,
  ColorType,
  IChartApi,
  ISeriesApi,
  LineStyle,
  Time,
  UTCTimestamp,
  createChart,
} from "lightweight-charts";
import { ChartPoint } from "@/lib/api";

type Props = {
  candles: ChartPoint[];
  levels: Record<string, number | null>;
};

const LEVEL_COLOURS: Record<string, string> = {
  pdh: "#f85149",
  pdl: "#3fb950",
  wh: "#d29922",
  wl: "#d29922",
  vwap: "#3aa0ff",
  london_high: "#a371f7",
  london_low: "#a371f7",
  ny_high: "#79c0ff",
  ny_low: "#79c0ff",
  tokyo_high: "#56d364",
  tokyo_low: "#56d364",
  or_high: "#ff8e8e",
  or_low: "#ff8e8e",
};

export default function ChartModule({ candles, levels }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current || candles.length === 0) return;
    const chart: IChartApi = createChart(ref.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "#0b0e14" },
        textColor: "#e6edf3",
      },
      grid: {
        vertLines: { color: "#1f2632" },
        horzLines: { color: "#1f2632" },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#1f2632" },
      timeScale: { borderColor: "#1f2632", timeVisible: true, secondsVisible: false },
    });

    const series: ISeriesApi<"Candlestick"> = chart.addCandlestickSeries({
      upColor: "#3fb950",
      downColor: "#f85149",
      borderUpColor: "#3fb950",
      borderDownColor: "#f85149",
      wickUpColor: "#3fb950",
      wickDownColor: "#f85149",
    });

    const data = candles.map((c) => ({
      time: (Math.floor(new Date(c.ts).getTime() / 1000) as UTCTimestamp),
      open: c.o,
      high: c.h,
      low: c.l,
      close: c.c,
    }));
    series.setData(data);

    // Level price lines
    for (const [k, v] of Object.entries(levels)) {
      if (v == null || Number.isNaN(v)) continue;
      const color = LEVEL_COLOURS[k] ?? "#8b97a8";
      series.createPriceLine({
        price: v,
        color,
        lineWidth: 1,
        lineStyle: k === "vwap" ? LineStyle.Solid : LineStyle.Dashed,
        axisLabelVisible: true,
        title: k.toUpperCase(),
      });
    }

    // Markers
    type Marker = {
      time: UTCTimestamp;
      position: "belowBar" | "aboveBar";
      color: string;
      shape: "arrowUp" | "arrowDown" | "circle";
      text: string;
    };
    const markers: Marker[] = candles
      .map((c): Marker | null => {
        const t = Math.floor(new Date(c.ts).getTime() / 1000) as UTCTimestamp;
        if (c.breakout_up)
          return { time: t, position: "belowBar", color: "#3fb950", shape: "arrowUp", text: "BO ↑" };
        if (c.breakout_dn)
          return { time: t, position: "aboveBar", color: "#f85149", shape: "arrowDown", text: "BO ↓" };
        if (c.absorption_up)
          return { time: t, position: "aboveBar", color: "#d29922", shape: "circle", text: "ABS R" };
        if (c.absorption_dn)
          return { time: t, position: "belowBar", color: "#d29922", shape: "circle", text: "ABS S" };
        return null;
      })
      .filter((m): m is Marker => m !== null);
    series.setMarkers(markers);

    chart.timeScale().fitContent();
    const onResize = () => chart.applyOptions({});
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.remove();
    };
  }, [candles, levels]);

  return <div ref={ref} className="w-full h-[500px]" />;
}
