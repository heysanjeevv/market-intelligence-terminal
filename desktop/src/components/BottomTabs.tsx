import { useState } from "react";
import BusinessAnalysis from "./BusinessAnalysis";
import { News, Technicals } from "./Views";

/* eslint-disable @typescript-eslint/no-explicit-any */
const TABS = ["Business Analysis", "Technicals", "News"] as const;

/** Bottom tabs of the optional full terminal: same three sections as the popup. */
export default function BottomTabs({ symbol, tf, smc, kind }: { symbol: string; tf: string; smc: any; kind: string }) {
  const saved = localStorage.getItem("mit.tab") as (typeof TABS)[number] | null;
  const [tab, setTab] = useState<(typeof TABS)[number]>(saved && TABS.includes(saved) ? saved : "Business Analysis");
  const choose = (x: (typeof TABS)[number]) => { setTab(x); localStorage.setItem("mit.tab", x); };
  return (
    <section className="bottom">
      <div className="tabs">{TABS.map((x) => <button key={x} className={x === tab ? "on" : ""} onClick={() => choose(x)}>{x}</button>)}</div>
      <div className="tab-body">
        {tab === "Business Analysis" && <BusinessAnalysis symbol={symbol} kind={kind} />}
        {tab === "Technicals" && <Technicals smc={smc} tf={tf} />}
        {tab === "News" && <News symbol={symbol} />}
      </div>
    </section>
  );
}
