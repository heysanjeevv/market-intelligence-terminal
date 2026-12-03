// Canvas ticker renderer.
//
// Design: items are rasterised ONCE into an offscreen "strip" canvas (re-rasterised only when data
// changes). Each animation frame just blits that strip at a sub-pixel offset, tiling it as many
// times as needed to cover the viewport. This gives a seamless infinite loop with no DOM reflow,
// no gaps and no visible reset: offset wraps modulo the strip width, which is invisible because
// tile N+1 is pixel-identical to tile N. Numbers use tabular (monospaced) digits so item widths
// stay constant as prices tick, so rebuilding the strip never shifts items under the viewer.

export type TapeItem = {
  symbol: string;
  ltp: number;
  change: number;
  changePct: number;
  status: string; // live | delayed | demo | stale | offline
};

export type TapeOptions = {
  speed: number;     // px per second
  fontSize: number;  // css px
  height: number;    // css px
  gap: number;       // css px between items
};

export const DEFAULT_TAPE: TapeOptions = { speed: 70, fontSize: 15, height: 40, gap: 34 };

const PALETTES = {
  dark: { bg: "#0b0e12", symbol: "#e6eaf0", price: "#a3adbb", up: "#22c55e", down: "#f05252", flat: "#8592a3",
          stale: "#5d6877", sep: "#262e3a", badgeBg: "#151a21", badgeText: "#f5a524", live: "#22c55e", grip: "#5d6877" },
  light: { bg: "#ffffff", symbol: "#17202b", price: "#4d5b6c", up: "#15924a", down: "#d93636", flat: "#8592a3",
           stale: "#9aa5b4", sep: "#e3e7ed", badgeBg: "#f2f4f7", badgeText: "#b7791f", live: "#15924a", grip: "#9aa5b4" },
};
let C = PALETTES.dark;

type Hit = { x0: number; x1: number; symbol: string };

export class TickerTape {
  private ctx: CanvasRenderingContext2D;
  private strip: HTMLCanvasElement = document.createElement("canvas");
  private stripW = 1;
  private hits: Hit[] = [];
  private offset = 0;
  private last = 0;
  private paused = false;
  private resumeTimer: number | undefined;
  private raf = 0;
  private items: TapeItem[] = [];
  private lastLtp = new Map<string, number>();
  private flash = new Map<string, { t: number; up: boolean }>(); // recent price changes → brief highlight
  private lastFlashRebuild = 0;
  private static FLASH_MS = 900;
  private static ARROW = 28;                       // width of each ‹ › button
  private anim: { from: number; to: number; t0: number } | null = null;
  private hoverArrow: "left" | "right" | "collapse" | null = null;
  private static COLLAPSE = 28;                    // width of the "–" collapse button at the far right
  /** Collapsed = small pill showing one headline quote; click it to expand. */
  collapsed = false;
  onCollapse?: () => void;
  onExpand?: () => void;
  private dpr = 1;
  private badge = "";
  private badgeW = 0;

  /** Called on mousedown over the left drag handle (the badge). */
  onHandleDown?: (e: MouseEvent) => void;
  /** Called on mousedown on the top/bottom edge (to change the ticker's height). */
  onHeightDown?: (e: MouseEvent, edge: "top" | "bottom") => void;
  private static EDGE = 5;

  constructor(private canvas: HTMLCanvasElement, private opts: TapeOptions = DEFAULT_TAPE,
              private onClick?: (symbol: string) => void) {
    const ctx = canvas.getContext("2d", { alpha: false });
    if (!ctx) throw new Error("2D canvas unavailable");
    this.ctx = ctx;
    // Hover pauses. Resume never depends on a single "mouseleave": when a popup/window opens over
    // the tape, macOS may not deliver it, so every exit path schedules a resume after 1 s.
    canvas.addEventListener("mouseenter", () => this.hoverPause());
    canvas.addEventListener("mousemove", () => { if (!this.paused && this.resumeTimer === undefined) this.hoverPause(); });
    canvas.addEventListener("mouseleave", () => { this.hoverArrow = null; this.scheduleResume(1000); });
    window.addEventListener("blur", () => this.scheduleResume(1000));
    canvas.addEventListener("click", (e) => { if (this.handleClick(e)) this.scheduleResume(1000); });
    canvas.addEventListener("mousedown", (e) => {
      const r = canvas.getBoundingClientRect();
      const x = e.clientX - r.left;
      if (e.button !== 0) return;
      const y = e.clientY - r.top;
      if (this.collapsed) { if (x <= 30) this.onHandleDown?.(e); return; }
      if (this.onHeightDown && y < TickerTape.EDGE) { this.onHeightDown(e, "top"); return; }
      if (this.onHeightDown && y > r.height - TickerTape.EDGE) { this.onHeightDown(e, "bottom"); return; }
      if (this.onHandleDown && x < this.badgeW) this.onHandleDown(e);
    });
    canvas.addEventListener("mousemove", (e) => {
      const r = canvas.getBoundingClientRect();
      const x = e.clientX - r.left;
      const y = e.clientY - r.top;
      if (this.collapsed) { canvas.style.cursor = x <= 30 ? "grab" : "pointer"; this.hoverArrow = null; return; }
      const edge = this.onHeightDown && (y < TickerTape.EDGE || y > r.height - TickerTape.EDGE);
      this.hoverArrow = edge ? null : this.arrowAt(x, r.width);
      canvas.style.cursor = edge ? "ns-resize" : x < this.badgeW ? "grab" : "pointer";
    });
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
  }

  private hoverPause() {
    clearTimeout(this.resumeTimer);
    this.resumeTimer = undefined;
    this.paused = true;
  }

  /** Resume scrolling after `ms` (called on mouse leave, click, window blur, popup close). */
  scheduleResume(ms = 1000) {
    clearTimeout(this.resumeTimer);
    this.resumeTimer = window.setTimeout(() => { this.paused = false; this.resumeTimer = undefined; }, ms);
  }

  setTheme(t: "dark" | "light") {
    C = PALETTES[t] ?? PALETTES.dark;
    this.rebuild();
  }

  setOptions(o: Partial<TapeOptions>) {
    this.opts = { ...this.opts, ...o };
    this.rebuild();
  }

  /** Fixed label drawn at the left edge, e.g. "DEMO" or "DELAYED 15m · 14:02:11". */
  setBadge(text: string) {
    this.badge = text;
    this.rebuild();
  }

  setItems(items: TapeItem[]) {
    const now = performance.now();
    for (const it of items) {
      const prev = this.lastLtp.get(it.symbol);
      if (prev !== undefined && prev !== it.ltp) this.flash.set(it.symbol, { t: now, up: it.ltp > prev });
      this.lastLtp.set(it.symbol, it.ltp);
    }
    this.items = items;
    this.rebuild();
  }

  start() {
    const frame = (ts: number) => {
      const dt = this.last ? Math.min(0.1, (ts - this.last) / 1000) : 0;
      this.last = ts;
      if (this.anim) {  // ‹ › step: ease to the target item, then continue normally
        const k = Math.min(1, (ts - this.anim.t0) / 320);
        const e = 1 - Math.pow(1 - k, 3);
        this.offset = ((this.anim.from + (this.anim.to - this.anim.from) * e) % this.stripW + this.stripW) % this.stripW;
        if (k >= 1) this.anim = null;
      } else if (!this.paused) this.offset = (this.offset + this.opts.speed * dt) % this.stripW;
      // while any price is flashing, re-rasterise ~20×/s so the highlight fades smoothly
      if (this.flash.size && ts - this.lastFlashRebuild > 50) { this.lastFlashRebuild = ts; this.rebuild(); }
      this.draw();
      this.raf = requestAnimationFrame(frame);
    };
    this.raf = requestAnimationFrame(frame);
  }

  stop() { cancelAnimationFrame(this.raf); }

  private font(weight: number) {
    return `${weight} ${this.opts.fontSize}px -apple-system, "SF Pro Text", "Segoe UI", Inter, sans-serif`;
  }

  private numFont() {
    // tabular figures keep widths stable while prices change
    return `500 ${this.opts.fontSize}px "SF Mono", Menlo, Consolas, "Roboto Mono", monospace`;
  }

  private resize() {
    this.dpr = window.devicePixelRatio || 1;
    const r = this.canvas.getBoundingClientRect();
    this.canvas.width = Math.max(1, Math.round(r.width * this.dpr));
    this.canvas.height = Math.max(1, Math.round(r.height * this.dpr));
    this.rebuild();
  }

  private rebuild() {
    const ctx = this.strip.getContext("2d")!;
    const h = this.canvas.getBoundingClientRect().height || this.opts.height;
    const segs: { x: number; w: number; item: TapeItem; parts: { text: string; font: string; color: string; w: number }[] }[] = [];
    let x = 0;
    for (const it of this.items) {
      const dir = it.change > 0 ? C.up : it.change < 0 ? C.down : C.flat;
      const color = dir; // always red/green by direction; freshness is shown in the left badge
      const arrow = it.change > 0 ? "▲" : it.change < 0 ? "▼" : "■";
      const sign = it.change > 0 ? "+" : "";
      const parts = [
        { text: it.symbol, font: this.font(700), color },                 // symbol in green/red (day direction)
        { text: "  " + fmtFixed(it.ltp), font: this.numFont(), color: C.symbol }, // price stays bright & readable
        { text: ` ${arrow} `, font: this.font(600), color },
        { text: `${sign}${fmtFixed(it.change)} (${sign}${it.changePct.toFixed(2)}%)`, font: this.numFont(), color },
      ].map((p) => { ctx.font = p.font; return { ...p, w: ctx.measureText(p.text).width }; });
      const w = parts.reduce((a, p) => a + p.w, 0);
      segs.push({ x, w, item: it, parts });
      x += w + this.opts.gap;
    }
    this.stripW = Math.max(1, Math.ceil(x));
    this.strip.width = Math.ceil(this.stripW * this.dpr);
    this.strip.height = Math.ceil(h * this.dpr);
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.fillStyle = C.bg;
    ctx.fillRect(0, 0, this.stripW, h);
    ctx.textBaseline = "middle";
    this.hits = [];
    const now = performance.now();
    for (const [sym, f] of this.flash) if (now - f.t > TickerTape.FLASH_MS) this.flash.delete(sym);
    for (const s of segs) {
      const f = this.flash.get(s.item.symbol);
      let strong = false;
      if (f) {
        // exchange-board "pop": solid green/red box behind the whole item, fading out
        const age = (now - f.t) / TickerTape.FLASH_MS;
        const a = Math.max(0, 1 - age);
        strong = age < 0.4;  // at the peak, text turns white on the solid box
        const pad = 6, y0 = h * 0.12, hh = h * 0.76;
        ctx.globalAlpha = 0.25 + 0.65 * a * a;
        ctx.fillStyle = f.up ? C.up : C.down;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(s.x - pad, y0, s.w + pad * 2, hh, 5) : ctx.rect(s.x - pad, y0, s.w + pad * 2, hh);
        ctx.fill();
        ctx.globalAlpha = 1;
      }
      let px = s.x;
      for (const p of s.parts) {
        ctx.font = p.font;
        ctx.fillStyle = strong ? "#ffffff" : p.color;
        ctx.fillText(p.text, px, h / 2 + 1);
        px += p.w;
      }
      ctx.fillStyle = C.sep;
      ctx.fillRect(s.x + s.w + this.opts.gap / 2, h * 0.3, 1, h * 0.4);
      this.hits.push({ x0: s.x, x1: s.x + s.w + this.opts.gap, symbol: s.item.symbol });
    }
    this.offset %= this.stripW;
    ctx.font = this.font(700);
    this.badgeW = this.badge ? ctx.measureText("⋮⋮ " + this.badge).width + 22 : 0;
  }

  private draw() {
    const { ctx, dpr } = this;
    const W = this.canvas.width / dpr;
    const H = this.canvas.height / dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = C.bg;
    ctx.fillRect(0, 0, W, H);
    if (this.collapsed) { this.drawCollapsed(W, H); return; }
    if (!this.items.length) {
      ctx.fillStyle = C.flat;
      ctx.font = this.font(500);
      ctx.textBaseline = "middle";
      ctx.fillText("Connecting to market data…", 12, H / 2);
      return;
    }
    // Blit the strip as many times as required to cover [badgeW, W]. Fractional offsets are
    // allowed: drawImage interpolates, giving smooth sub-pixel motion at any speed.
    const sw = this.stripW;
    const start = this.badgeW + TickerTape.ARROW;
    for (let x = start - this.offset; x < W; x += sw) {
      ctx.drawImage(this.strip, 0, 0, this.strip.width, this.strip.height, x, 0, sw, H);
    }
    this.drawArrow(this.badgeW, H, "left");
    this.drawArrow(W - TickerTape.COLLAPSE - TickerTape.ARROW, H, "right");
    this.drawCollapse(W - TickerTape.COLLAPSE, H);
    if (this.badge) {
      ctx.fillStyle = C.badgeBg;
      ctx.fillRect(0, 0, this.badgeW, H);
      ctx.fillStyle = this.badge.startsWith("LIVE") ? C.up : "#f59e0b";
      ctx.font = this.font(700);
      ctx.textBaseline = "middle";
      ctx.fillStyle = C.grip;
      ctx.fillText("⋮⋮", 9, H / 2 + 1);
      ctx.fillStyle = this.badge.startsWith("LIVE") ? C.live : C.badgeText;
      ctx.fillText(this.badge, 9 + ctx.measureText("⋮⋮ ").width, H / 2 + 1);
    }
  }

  private drawArrow(x: number, H: number, side: "left" | "right") {
    const { ctx } = this;
    const a = TickerTape.ARROW;
    ctx.fillStyle = this.hoverArrow === side ? C.sep : C.badgeBg;
    ctx.fillRect(x, 0, a, H);
    ctx.fillStyle = this.hoverArrow === side ? C.symbol : C.price;
    const cx = x + a / 2, cy = H / 2, sz = Math.max(4, Math.min(7, H * 0.17));
    ctx.beginPath();  // chevron
    if (side === "left") { ctx.moveTo(cx + sz * 0.5, cy - sz); ctx.lineTo(cx - sz * 0.6, cy); ctx.lineTo(cx + sz * 0.5, cy + sz); }
    else { ctx.moveTo(cx - sz * 0.5, cy - sz); ctx.lineTo(cx + sz * 0.6, cy); ctx.lineTo(cx - sz * 0.5, cy + sz); }
    ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.lineCap = "round";
    ctx.strokeStyle = ctx.fillStyle as string;
    ctx.stroke();
  }

  private arrowAt(x: number, width: number): "left" | "right" | "collapse" | null {
    if (x >= this.badgeW && x < this.badgeW + TickerTape.ARROW) return "left";
    if (this.onCollapse && x >= width - TickerTape.COLLAPSE) return "collapse";
    const rightStart = width - (this.onCollapse ? TickerTape.COLLAPSE : 0) - TickerTape.ARROW;
    if (x >= rightStart) return "right";
    return null;
  }

  private drawCollapse(x: number, H: number) {
    if (!this.onCollapse) return;
    const { ctx } = this, a = TickerTape.COLLAPSE;
    ctx.fillStyle = this.hoverArrow === "collapse" ? C.sep : C.badgeBg;
    ctx.fillRect(x, 0, a, H);
    ctx.fillStyle = this.hoverArrow === "collapse" ? C.symbol : C.price;
    ctx.fillRect(x + a / 2 - 6, H / 2 - 1, 12, 2);  // "–"
  }

  /** Compact pill: grip · 📈 · headline symbol price change · expand chevron. */
  private drawCollapsed(W: number, H: number) {
    const { ctx } = this;
    ctx.fillStyle = C.badgeBg;
    ctx.fillRect(0, 0, W, H);
    ctx.textBaseline = "middle";
    ctx.font = this.font(700);
    ctx.fillStyle = C.grip;
    ctx.fillText("⋮⋮", 8, H / 2 + 1);
    const it = this.items.find((i) => i.symbol === "NIFTY 50") ?? this.items[0];
    let x = 8 + ctx.measureText("⋮⋮ ").width;
    if (it) {
      const col = it.change > 0 ? C.up : it.change < 0 ? C.down : C.flat;
      const f = this.flash.get(it.symbol);
      if (f && performance.now() - f.t < TickerTape.FLASH_MS) {
        ctx.globalAlpha = 0.35 * (1 - (performance.now() - f.t) / TickerTape.FLASH_MS);
        ctx.fillStyle = f.up ? C.up : C.down;
        ctx.fillRect(x - 4, H * 0.15, W - x - 22, H * 0.7);
        ctx.globalAlpha = 1;
      }
      const parts: [string, string, string][] = [
        [it.symbol.replace("NIFTY 50", "NIFTY"), this.font(700), col],
        [" " + fmtFixed(it.ltp), this.numFont(), C.symbol],
        [` ${it.change >= 0 ? "▲" : "▼"}${Math.abs(it.changePct).toFixed(2)}%`, this.numFont(), col],
      ];
      for (const [t, fnt, c] of parts) { ctx.font = fnt; ctx.fillStyle = c; ctx.fillText(t, x, H / 2 + 1); x += ctx.measureText(t).width; }
    }
    ctx.strokeStyle = C.price; ctx.lineWidth = 2; ctx.lineCap = "round"; ctx.lineJoin = "round";
    const cx = W - 12, cy = H / 2, s = Math.max(4, Math.min(6, H * 0.15));  // expand chevron "⌃"
    ctx.beginPath(); ctx.moveTo(cx - s, cy + s / 2); ctx.lineTo(cx, cy - s / 2); ctx.lineTo(cx + s, cy + s / 2); ctx.stroke();
  }

  /** Jump to the next (+1) or previous (-1) ticker item with a short slide. */
  step(dir: 1 | -1) {
    if (!this.hits.length) return;
    const cur = this.anim ? this.anim.to : this.offset;
    const sx = ((cur % this.stripW) + this.stripW) % this.stripW;
    let i = this.hits.findIndex((h) => sx >= h.x0 && sx < h.x1);
    if (i < 0) i = 0;
    let target: number;
    if (dir > 0) {
      target = i + 1 < this.hits.length ? this.hits[i + 1].x0 : this.stripW + this.hits[0].x0;
    } else {
      const atStart = sx - this.hits[i].x0 < 6;
      const j = atStart ? i - 1 : i;
      target = j >= 0 ? this.hits[j].x0 : this.hits[this.hits.length - 1].x0 - this.stripW;
    }
    // keep the slide continuous across the wrap-around point
    const base = cur - sx;
    this.anim = { from: cur, to: base + target, t0: performance.now() };
  }

  /** Returns true when a stock was clicked (its popup opens), false for arrows/handles/edges. */
  private handleClick(e: MouseEvent): boolean {
    const r = this.canvas.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    if (this.collapsed) { if (x > 30) this.onExpand?.(); return false; }
    if (this.onHeightDown && (y < TickerTape.EDGE || y > r.height - TickerTape.EDGE)) return false;
    const arrow = this.arrowAt(x, r.width);
    if (arrow === "collapse") { this.onCollapse?.(); return false; }
    if (arrow) { this.step(arrow === "right" ? 1 : -1); return false; }
    if (x < this.badgeW || !this.hits.length) return false;
    const sx = (((x - this.badgeW - TickerTape.ARROW + this.offset) % this.stripW) + this.stripW) % this.stripW;
    const hit = this.hits.find((h) => sx >= h.x0 && sx < h.x1);
    if (hit) this.onClick?.(hit.symbol);
    return !!hit;
  }
}

function fmtFixed(n: number) {
  return n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
