import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Marker, Zone } from "./Chart";

export type SmcResult = any; // eslint-disable-line @typescript-eslint/no-explicit-any

export function useSmc(symbol: string, tf: string) {
  const [data, setData] = useState<SmcResult | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [markers, setMarkers] = useState<Marker[]>([]);
  useEffect(() => {
    let off = false;
    setData(null); setZones([]); setMarkers([]);
    api<SmcResult>(`/api/smc/${encodeURIComponent(symbol)}?tf=${tf}`).then((d) => {
      if (off) return;
      setData(d);
      setZones(d.chart_zones ?? []);
      setMarkers(d.chart_markers ?? []);
    }).catch(() => !off && setData(null));
    return () => { off = true; };
  }, [symbol, tf]);
  return { data, zones, markers };
}
