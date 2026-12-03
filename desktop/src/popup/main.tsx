import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import StockPopup from "./StockPopup";
import PopupSettings from "./PopupSettings";
import { isNative, isTauri, nativeApi } from "../lib/api";
import "../styles.css";
import { initTheme } from "../lib/theme";

initTheme();

function PopupApp() {
  const [symbol, setSymbol] = useState(new URLSearchParams(location.search).get("symbol") ?? (isNative() ? "" : "NIFTY 50"));
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === "Escape" && symbol === "__settings__") close(); };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  });

  useEffect(() => {
    // Desktop: the ticker re-uses one popup window and tells it which symbol to show.
    if (isTauri()) {
      let un: (() => void) | undefined;
      import("@tauri-apps/api/event").then(({ listen }) => listen<string>("open-symbol", (e) => setSymbol(e.payload)).then((u) => (un = u)));
      return () => un?.();
    }
    // Browser preview: the simulated desktop page sends the symbol via postMessage.
    const h = (e: MessageEvent) => { if (e.data?.type === "mit-open") setSymbol(e.data.symbol); };
    window.addEventListener("message", h);
    return () => window.removeEventListener("message", h);
  }, []);

  const close = async () => {
    if (isTauri()) {
      const { getCurrentWindow } = await import("@tauri-apps/api/window");
      await getCurrentWindow().hide();
    } else if (isNative()) {
      await (await nativeApi()).close_popup();
    } else {
      window.parent.postMessage({ type: "mit-close" }, location.origin);
    }
  };
  // Native popover: clicking anywhere outside the popup dismisses it.
  useEffect(() => {
    if (!isNative()) return;
    const h = () => close();
    window.addEventListener("blur", h);
    return () => window.removeEventListener("blur", h);
  });

  if (!symbol) return null; // native popup waits hidden until a stock is clicked (no preloading)
  if (symbol === "__settings__") return <PopupSettings onClose={close} />;
  return <StockPopup symbol={symbol} onClose={close} onSymbol={setSymbol} onSettings={() => setSymbol("__settings__")} />;
}

createRoot(document.getElementById("root")!).render(<StrictMode><PopupApp /></StrictMode>);
