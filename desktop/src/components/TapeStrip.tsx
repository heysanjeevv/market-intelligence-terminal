import { useEffect, useRef } from "react";
import { attachFeed, loadTapePrefs } from "../ticker/feed";
import { TickerTape } from "../ticker/TickerTape";

/** The same canvas ticker, embedded at the bottom of the dashboard (browser/dev mode, or when the
 *  standalone always-on-top ticker window is hidden). */
export default function TapeStrip({ onSymbol }: { onSymbol: (s: string) => void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const cb = useRef(onSymbol);
  cb.current = onSymbol;
  useEffect(() => {
    const tape = new TickerTape(ref.current!, loadTapePrefs(), (s) => cb.current(s));
    tape.start();
    let stop: (() => void) | undefined;
    attachFeed(tape).then((s) => (stop = s)).catch((e) => tape.setBadge(`ERROR · ${e.message ?? e}`));
    return () => { tape.stop(); stop?.(); };
  }, []);
  return <div className="tape-host"><canvas ref={ref} /></div>;
}
