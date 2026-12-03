import { useEffect, useRef, useState } from "react";
import {
  CandlestickSeries, ColorType, createChart, createSeriesMarkers, CrosshairMode, HistogramSeries,
  IChartApi, ISeriesApi, LineSeries, SeriesMarker, Time, UTCTimestamp, IPriceLine,
} from "lightweight-charts";
import { api, Bar } from "../lib/api";
import { cssVar } from "../lib/theme";

function chartTheme() {
  return {
    layout: { background: { type: ColorType.Solid, color: cssVar("--chart-bg") || "#0e1116" }, textColor: cssVar("--text-3") || "#8b96a5", fontSize: 11 },
    grid: { vertLines: { color: cssVar("--chart-grid") }, horzLines: { color: cssVar("--chart-grid") } },
    rightPriceScale: { borderColor: cssVar("--border") },
    timeScale: { borderColor: cssVar("--border"), timeVisible: true, secondsVisible: false },
  };
}
const upC = () => cssVar("--up") || "#22c55e";
const downC = () => cssVar("--down") || "#ef4444";

export type Zone = { kind: string; direction: "bullish" | "bearish"; top: number; bottom: number;
  start_time: number; end_time: number | null; status: string; label: string };
export type Marker = { time: number; position: "above" | "below"; text: string; color: string };

export const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d", "1w", "1M"] as const;
const IST = 19800; // display exchange time (IST) on the time axis

type Props = {
  symbol: string; tf: string; style: "candles" | "line";
  zones?: Zone[]; markers?: Marker[]; onBars?: (bars: Bar[]) => void; drawMode: boolean;
};

export default function Chart({ symbol, tf, style, zones = [], markers = [], onBars, drawMode }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLCanvasElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const main = useRef<ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | null>(null);
  const vol = useRef<ISeriesApi<"Histogram"> | null>(null);
  const markerApi = useRef<ReturnType<typeof createSeriesMarkers<Time>> | null>(null);
  const lines = useRef<IPriceLine[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [mode, setMode] = useState("");
  const [themeRev, setThemeRev] = useState(0);
  useEffect(() => {
    const h = () => { chart.current?.applyOptions(chartTheme()); setThemeRev((r) => r + 1); };
    window.addEventListener("mit-theme", h);
    return () => window.removeEventListener("mit-theme", h);
  }, []);
  const [source, setSource] = useState("");

  // create chart once
  useEffect(() => {
    const c = createChart(box.current!, {
      autoSize: true,
      ...chartTheme(),
      crosshair: { mode: CrosshairMode.Normal },
    });
    chart.current = c;
    return () => { c.remove(); chart.current = null; main.current = null; vol.current = null; markerApi.current = null; };
  }, []);

  // (re)build series + data on symbol/tf/style change
  useEffect(() => {
    const c = chart.current!;
    let cancelled = false;
    if (main.current) c.removeSeries(main.current);
    if (vol.current) c.removeSeries(vol.current);
    lines.current = [];
    main.current = style === "candles"
      ? c.addSeries(CandlestickSeries, { upColor: upC(), downColor: downC(), borderVisible: false, wickUpColor: upC(), wickDownColor: downC() })
      : c.addSeries(LineSeries, { color: cssVar("--accent") || "#4f8cff", lineWidth: 2 });
    vol.current = c.addSeries(HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    c.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    main.current.priceScale().applyOptions({ scaleMargins: { top: 0.06, bottom: 0.2 } });
    markerApi.current = createSeriesMarkers(main.current as ISeriesApi<"Candlestick">, []);
    setErr(null);
    api<{ bars: Bar[]; mode: string; source: string }>(`/api/candles/${encodeURIComponent(symbol)}?tf=${tf}&bars=600`)
      .then((d) => {
        if (cancelled) return;
        setMode(d.mode);
        setSource(d.source);
        const t = (b: Bar) => (b.time + IST) as UTCTimestamp;
        if (style === "candles") (main.current as ISeriesApi<"Candlestick">).setData(d.bars.map((b) => ({ time: t(b), open: b.open, high: b.high, low: b.low, close: b.close })));
        else (main.current as ISeriesApi<"Line">).setData(d.bars.map((b) => ({ time: t(b), value: b.close })));
        vol.current!.setData(d.bars.map((b) => ({ time: t(b), value: b.volume, color: (b.close >= b.open ? upC() : downC()) + "44" })));
        c.timeScale().fitContent();
        c.timeScale().scrollToPosition(5, false);
        onBars?.(d.bars);
      })
      .catch((e) => !cancelled && setErr(String(e.message ?? e)));
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, tf, style, themeRev]);

  // markers (BOS / CHoCH / sweeps)
  useEffect(() => {
    markerApi.current?.setMarkers(
      markers.map((m): SeriesMarker<Time> => ({
        time: (m.time + IST) as UTCTimestamp, position: m.position === "above" ? "aboveBar" : "belowBar",
        shape: m.position === "above" ? "arrowDown" : "arrowUp", color: m.color, text: m.text, size: 0.6,
      })).sort((a, b) => (a.time as number) - (b.time as number)),
    );
  }, [markers]);

  // zone overlay (order blocks, FVGs, premium/discount) drawn on a canvas above the chart
  useEffect(() => {
    const c = chart.current;
    const cv = overlay.current;
    if (!c || !cv) return;
    const draw = () => {
      const s = main.current;
      if (!s) return;
      const dpr = window.devicePixelRatio || 1;
      const r = cv.getBoundingClientRect();
      cv.width = r.width * dpr; cv.height = r.height * dpr;
      const ctx = cv.getContext("2d")!;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, r.width, r.height);
      const plotW = r.width - c.priceScale("right").width();
      for (const z of zones) {
        const y1 = s.priceToCoordinate(z.top); const y2 = s.priceToCoordinate(z.bottom);
        if (y1 == null || y2 == null) continue;
        const xs = c.timeScale().timeToCoordinate((z.start_time + IST) as UTCTimestamp);
        const xe = z.end_time ? c.timeScale().timeToCoordinate((z.end_time + IST) as UTCTimestamp) : null;
        const x0 = xs ?? 0;
        const x1 = Math.min(plotW, xe ?? plotW);
        if (x1 <= x0) continue;
        const bull = z.direction === "bullish";
        const alpha = z.status === "fresh" ? "33" : "14";
        ctx.fillStyle = (z.kind === "fvg" ? (bull ? "#38bdf8" : "#f472b6") : bull ? "#22c55e" : "#ef4444") + alpha;
        ctx.fillRect(x0, Math.min(y1, y2), x1 - x0, Math.abs(y2 - y1));
        ctx.fillStyle = cssVar("--text-2") || "#cbd5e1";
        ctx.font = "10px -apple-system, sans-serif";
        ctx.fillText(z.label, x0 + 3, Math.min(y1, y2) + 10);
      }
    };
    draw();
    c.timeScale().subscribeVisibleLogicalRangeChange(draw);
    const ro = new ResizeObserver(draw);
    ro.observe(cv);
    const id = window.setInterval(draw, 500); // keeps up with vertical autoscale
    return () => { c.timeScale().unsubscribeVisibleLogicalRangeChange(draw); ro.disconnect(); clearInterval(id); };
  }, [zones, themeRev]);

  // horizontal-line drawing tool
  useEffect(() => {
    const c = chart.current;
    if (!c || !drawMode) return;
    const h = (p: { point?: { y: number } }) => {
      if (!p.point || !main.current) return;
      const price = main.current.coordinateToPrice(p.point.y);
      if (price == null) return;
      lines.current.push(main.current.createPriceLine({ price, color: "#eab308", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "H-line" }));
    };
    c.subscribeClick(h);
    return () => c.unsubscribeClick(h);
  }, [drawMode]);

  return (
    <div className="chart-box">
      <div ref={box} style={{ position: "absolute", inset: 0 }} />
      <canvas ref={overlay} className="overlay" style={{ width: "100%", height: "100%" }} />
      {mode === "demo" && <div style={{ position: "absolute", top: 8, left: 10, zIndex: 4 }} className="badge demo">DEMO · synthetic prices</div>}
      {source.includes("fallback") && <div style={{ position: "absolute", top: 8, left: 10, zIndex: 4 }} className="badge delayed" title={source}>Chart: Yahoo (broker busy, fallback)</div>}
      {err && <div className="empty" style={{ position: "absolute", inset: 0, zIndex: 5 }}>Chart unavailable: {err}</div>}
    </div>
  );
}

