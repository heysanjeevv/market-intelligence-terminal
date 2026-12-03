// Entry for the always-on-top ticker window (ticker.html).
// Clicking a symbol opens the stock popup just above the tape — no separate dashboard.
import { isNative, isTauri, nativeApi } from "../lib/api";
import { getTheme, initTheme } from "../lib/theme";
import { attachFeed, loadTapePrefs, TAPE_PREFS_KEY } from "./feed";
import { TickerTape } from "./TickerTape";

let lastX = 0;

async function openSymbol(symbol: string) {
  if (isTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("open_popup", { symbol, x: lastX });
  } else if (isNative()) {
    await (await nativeApi()).open_popup(symbol, lastX);
  } else {
    openSimPopup(symbol);
  }
}

// ---- browser preview: popup as an overlay above the tape ----
let frame: HTMLIFrameElement | null = null;
function openSimPopup(symbol: string) {
  const w = Math.min(1100, window.innerWidth * 0.96);
  const left = Math.max(8, Math.min(window.innerWidth - w - 8, lastX - w / 2));
  if (frame) {
    frame.contentWindow?.postMessage({ type: "mit-open", symbol }, location.origin);
  } else {
    frame = document.createElement("iframe");
    frame.className = "pop";
    frame.src = `/popup.html?symbol=${encodeURIComponent(symbol)}`;
    document.body.appendChild(frame);
  }
  frame.style.left = `${left}px`;
}
function closeSimPopup() { frame?.remove(); frame = null; }

if (!isTauri() && !isNative()) {
  document.body.classList.add("sim");
  const hint = document.createElement("div");
  hint.className = "hint";
  hint.textContent = "Browser preview of your desktop — the real app docks this ticker on the screen edge. Click any stock on the ticker. Right-click it for settings & API details. Drag the ⋮⋮ handle to move it — it snaps to the top or bottom edge.";
  document.body.appendChild(hint);
  window.addEventListener("message", (e) => { if (e.origin === location.origin && e.data?.type === "mit-close") closeSimPopup(); });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSimPopup(); });
  document.addEventListener("mousedown", (e) => { if (frame && e.target !== frame && e.target !== canvas) closeSimPopup(); });
}

const canvas = document.getElementById("tape") as HTMLCanvasElement;
canvas.addEventListener("mousedown", (e) => (lastX = e.clientX), true);
const tape = new TickerTape(canvas, loadTapePrefs(), openSymbol);
// Right-click anywhere on the ticker → settings (data source & API details, appearance).
canvas.addEventListener("contextmenu", (e) => { e.preventDefault(); lastX = e.clientX; openSymbol("__settings__"); });

// ---- drag & drop: grab the ⋮⋮ handle, drop anywhere, it snaps to the nearest top/bottom edge ----
const EDGE_KEY = "mit.tape.edge";
if (isNative()) {
  // Python follows the pointer and snaps the window to the nearest top/bottom edge on release.
  tape.onHandleDown = async (e) => { e.preventDefault(); await (await nativeApi()).drag_start(); };
  // top/bottom edge: drag to make the ticker thinner or thicker
  tape.onHeightDown = (e, edge) => {
    e.preventDefault();
    (window as unknown as { webkit?: { messageHandlers?: { mit?: { postMessage(m: unknown): void } } } })
      .webkit?.messageHandlers?.mit?.postMessage({ cmd: "height_start", edge });
  };
} else if (isTauri()) {
  import("@tauri-apps/api/event").then(({ listen }) => listen("open-settings", () => openSymbol("__settings__")));
  // Native drag; the Rust shell snaps the window to the nearest edge of the monitor it lands on.
  tape.onHandleDown = async () => {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    await getCurrentWindow().startDragging();
  };
} else {
  const applyEdge = (edge: string) => {
    canvas.style.top = edge === "top" ? "0px" : "";
    canvas.style.bottom = edge === "top" ? "" : "0px";
    document.body.dataset.edge = edge;
  };
  applyEdge(localStorage.getItem(EDGE_KEY) ?? "bottom");
  tape.onHandleDown = (down) => {
    down.preventDefault();
    closeSimPopup();
    canvas.style.cursor = "grabbing";
    const move = (e: MouseEvent) => { canvas.style.bottom = ""; canvas.style.top = `${Math.max(0, Math.min(window.innerHeight - 40, e.clientY - 20))}px`; };
    const up = (e: MouseEvent) => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      const edge = e.clientY < window.innerHeight / 2 ? "top" : "bottom";
      localStorage.setItem(EDGE_KEY, edge);
      applyEdge(edge);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };
}
tape.start();
initTheme();
tape.setTheme(getTheme());
window.addEventListener("mit-theme", (e) => tape.setTheme((e as CustomEvent).detail));
// Monitor-size scale from the native app: text and spacing grow/shrink with the screen.
(window as unknown as { __mitScale?: (s: number) => void }).__mitScale = (s: number) => {
  const p = loadTapePrefs();
  tape.setOptions({ fontSize: Math.round(p.fontSize * s), gap: Math.round(p.gap * s) });
};
if (isNative()) {
  (window as unknown as { webkit?: { messageHandlers?: { mit?: { postMessage(m: unknown): void } } } })
    .webkit?.messageHandlers?.mit?.postMessage({ cmd: "ticker_ready" });
}
// Collapse to a small pill / expand back. The native app resizes the window; the browser preview shrinks the canvas.
const postNative = (m: Record<string, unknown>) =>
  (window as unknown as { webkit?: { messageHandlers?: { mit?: { postMessage(m: unknown): void } } } }).webkit?.messageHandlers?.mit?.postMessage(m);
const setCollapsed = (on: boolean) => {
  tape.collapsed = on;
  if (!isNative()) {
    canvas.style.width = on ? "230px" : "";
    localStorage.setItem("mit.tape.collapsed", on ? "1" : "");
  }
};
tape.onCollapse = () => { setCollapsed(true); if (isNative()) postNative({ cmd: "collapse" }); };
tape.onExpand = () => { setCollapsed(false); if (isNative()) postNative({ cmd: "expand" }); };
(window as unknown as { __mitCollapsed?: (on: boolean) => void }).__mitCollapsed = (on) => setCollapsed(on);
if (!isNative() && localStorage.getItem("mit.tape.collapsed")) setCollapsed(true);
// The native app calls this when the popup closes, so the tape resumes 1 s later.
(window as unknown as { __mitResume?: () => void }).__mitResume = () => tape.scheduleResume(1000);
// (Re)subscribe the tape; Settings bumps "mit.tape.rev" when the stock list changes.
let stopFeed: (() => void) | undefined;
const startFeed = () => {
  stopFeed?.();
  attachFeed(tape).then((s) => (stopFeed = s)).catch((e) => tape.setBadge(`ERROR · ${String(e.message ?? e)}`));
};
startFeed();
window.addEventListener("storage", (e) => { if (e.key === "mit.tape.rev" || e.key === "mit.tape.mode") startFeed(); });

// Live-apply preference changes made in settings.
window.addEventListener("storage", (e) => { if (e.key === TAPE_PREFS_KEY) tape.setOptions(loadTapePrefs()); });
