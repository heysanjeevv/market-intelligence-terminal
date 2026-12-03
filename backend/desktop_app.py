"""Native macOS desktop runner (no Xcode / Rust needed) — pure PyObjC + WebKit.

Runs the analytics service in-process and shows two non-activating panels, each hosting a WKWebView:
  • ticker — full monitor width, docked to the bottom (or top) edge, above all windows, on every Space
             including other apps' full-screen Spaces (only panels of accessory apps may go there)
  • popup  — opens next to the ticker when a stock is clicked; hides on Esc or when it loses focus
Pages talk to Python through WebKit's message bridge: window.webkit.messageHandlers.mit.postMessage(...).
A menu-bar icon (📈) gives Settings, edge/monitor, show/hide and Quit. No Dock icon.

    open "Market Terminal.app"      (or: cd backend && .venv/bin/python desktop_app.py)
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import sys
import threading
import time
import traceback
from pathlib import Path

PORT = int(os.environ.get("MIT_DESKTOP_PORT", "8766"))
TOKEN = secrets.token_urlsafe(32)
os.environ["MIT_API_TOKEN"] = TOKEN          # must be set before app.main is imported
os.environ["MIT_PORT"] = str(PORT)
BASE = f"http://127.0.0.1:{PORT}"
FROZEN = getattr(sys, "frozen", False)  # True inside the standalone app bundle
if FROZEN:  # py2app: bundled files live in Contents/Resources (RESOURCEPATH); PyInstaller: sys._MEIPASS
    _res = Path(getattr(sys, "_MEIPASS", None) or os.environ.get("RESOURCEPATH", Path(sys.executable).resolve().parents[1] / "Resources"))
    DIST = _res / "desktop" / "dist"
else:
    DIST = Path(__file__).resolve().parent.parent / "desktop" / "dist"
STATE = Path.home() / ".market-terminal"
PREFS = STATE / "desktop.json"

import httpx  # noqa: E402
import objc  # noqa: E402
import uvicorn  # noqa: E402
from AppKit import (NSApplication, NSBackingStoreBuffered, NSColor, NSEvent, NSMenu, NSMenuItem, NSPanel,  # noqa: E402
                    NSScreen, NSStatusBar, NSVariableStatusItemLength)
from fastapi.staticfiles import StaticFiles  # noqa: E402
from Foundation import NSURL, NSObject, NSURLRequest  # noqa: E402
from PyObjCTools import AppHelper  # noqa: E402
from WebKit import WKUserScript, WKWebView, WKWebViewConfiguration  # noqa: E402

from app.main import app as api_app  # noqa: E402
from app import alerts as alerts_mod  # noqa: E402
import subprocess  # noqa: E402


LOGIN_PLIST = Path.home() / "Library" / "LaunchAgents" / "in.marketintel.terminal.login.plist"
APP_BUNDLE = (Path(sys.executable).resolve().parents[2] if FROZEN  # …/Market Terminal.app/Contents/MacOS/<exe>
              else Path(__file__).resolve().parent.parent / "Market Terminal.app")


def login_enabled() -> bool:
    return LOGIN_PLIST.exists()


def set_login(enabled: bool) -> None:
    """Start at login via a per-user LaunchAgent that opens the app bundle (removed when switched off)."""
    if not enabled:
        LOGIN_PLIST.unlink(missing_ok=True)
        return
    LOGIN_PLIST.parent.mkdir(parents=True, exist_ok=True)
    LOGIN_PLIST.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>in.marketintel.terminal.login</string>
  <key>ProgramArguments</key><array><string>/usr/bin/open</string><string>{APP_BUNDLE}</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
""")


def needs_onboarding() -> bool:
    from app.security import get_secret
    return not (get_secret("angel_api_key") or get_secret("kite_api_key"))


def mac_notify(ev: dict) -> None:
    """Show an alert as a macOS notification (Notification Centre banner with sound)."""
    esc = lambda t: str(t).replace("\\", "\\\\").replace('"', '\\"')[:220]  # noqa: E731
    script = f'display notification "{esc(ev.get("message", ""))}" with title "Market Terminal" subtitle "{esc(ev.get("title", ""))}" sound name "Glass"'
    subprocess.Popen(["/usr/bin/osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


alerts_mod.SINKS.append(mac_notify)

logging.getLogger("httpx").setLevel(logging.WARNING)

MIN_H, MAX_H = 24, 72  # allowed ticker heights (points)
TICKER_H = 40          # base height at a 1920-pt-wide screen; scaled per monitor (see scale_for)
POPUP_W, POPUP_H = 1100, 720


def scale_for(vf) -> float:
    """Gentle size scale for big/small monitors (points, so Retina is already handled)."""
    return max(0.9, min(1.3, vf.size.width / 1920.0))


def popup_size(vf) -> tuple[float, float]:
    """Popup takes ~62% x 72% of the monitor, within sensible limits."""
    w = max(820.0, min(1500.0, vf.size.width * 0.62))
    h = max(560.0, min(1000.0, vf.size.height * 0.72))
    return min(w, vf.size.width - 16), h
BEHAVIOR = (1 << 0) | (1 << 4) | (1 << 6) | (1 << 8)  # canJoinAllSpaces | stationary | ignoresCycle | fullScreenAuxiliary
STATUS_LEVEL = 25                                     # NSStatusWindowLevel
NONACTIVATING = 1 << 7                                # NSWindowStyleMaskNonactivatingPanel (borderless = 0)


def log_error(where: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "desktop-error.log", "a") as f:
        f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {where}\n{traceback.format_exc()}\n")


DEFAULT_PREFS = {"edge": "bottom", "screen": 0, "mode": "edge", "free_origin": None, "height": None, "width_frac": 1.0,
                 "collapsed": False}


def load_prefs() -> dict:
    try:
        return {**DEFAULT_PREFS, **json.loads(PREFS.read_text())}
    except (FileNotFoundError, ValueError):
        return dict(DEFAULT_PREFS)


def save_prefs(p: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    PREFS.write_text(json.dumps(p))


class KeyPanel(NSPanel):
    """Borderless non-activating panel that can still take keyboard focus (Spotlight-style)."""
    def canBecomeKeyWindow(self):
        return True


class Bridge(NSObject, protocols=[objc.protocolNamed("WKScriptMessageHandler")]):
    """Receives window.webkit.messageHandlers.mit.postMessage({cmd, ...}) from both pages."""
    def userContentController_didReceiveScriptMessage_(self, _ucc, message):
        try:
            body = dict(message.body())
            cmd = body.get("cmd")
            if cmd == "open_popup":
                D.open_popup(str(body.get("symbol", "")), float(body.get("x") or 0))
            elif cmd == "close_popup":
                D.close_popup()
            elif cmd == "drag_start":
                D.drag()
            elif cmd == "collapse":
                D.set_collapsed(True)
            elif cmd == "expand":
                D.set_collapsed(False)
            elif cmd == "set_login":
                set_login(bool(body.get("on")))
            elif cmd == "set_width":
                D.set_width(float(body.get("frac") or 1.0))
            elif cmd == "height_start":
                D.height_drag("bottom" if body.get("edge") == "bottom" else "top")
            elif cmd == "set_height":
                D.set_height(float(body.get("px") or TICKER_H))
            elif cmd == "dock":
                D.place_ticker(edge="top" if body.get("edge") == "top" else "bottom")
            elif cmd == "ticker_ready" and D.prefs.get("collapsed"):
                D.ticker_web.evaluateJavaScript_completionHandler_("window.__mitCollapsed && window.__mitCollapsed(true)", None)
                D.apply_scale(D.screens()[D.prefs.get("screen", 0) if D.prefs.get("screen", 0) < len(D.screens()) else 0].visibleFrame())
            elif cmd == "ticker_ready":  # page loaded: send it the monitor scale
                D.apply_scale(D.screens()[D.prefs.get("screen", 0) if D.prefs.get("screen", 0) < len(D.screens()) else 0].visibleFrame())
        except Exception:
            log_error("bridge")


def make_panel(frame, level: int, url: str, bridge, bg=(0.027, 0.035, 0.047)):
    panel = KeyPanel.alloc().initWithContentRect_styleMask_backing_defer_(frame, NONACTIVATING, NSBackingStoreBuffered, False)
    panel.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(*bg, 1.0))
    panel.setFloatingPanel_(True)     # resets level to "floating", so set the level after this
    panel.setLevel_(level)
    panel.setCollectionBehavior_(BEHAVIOR)
    panel.setHidesOnDeactivate_(False)
    panel.setReleasedWhenClosed_(False)
    panel.setAcceptsMouseMovedEvents_(True)
    cfg = WKWebViewConfiguration.alloc().init()
    ucc = cfg.userContentController()
    boot = f"window.__MIT_CFG__ = {json.dumps({'base': BASE, 'token': TOKEN})};"
    ucc.addUserScript_(WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(boot, 0, True))  # at document start
    ucc.addScriptMessageHandler_name_(bridge, "mit")
    web = WKWebView.alloc().initWithFrame_configuration_(panel.contentView().bounds(), cfg)
    web.setAutoresizingMask_(18)  # width | height sizable
    web.setValue_forKey_(False, "drawsBackground")
    panel.contentView().addSubview_(web)
    web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(url)))
    return panel, web


class Desktop:
    def __init__(self):
        self.prefs = load_prefs()
        self.ticker = self.ticker_web = self.popup = self.popup_web = None
        self.dragging = False
        self.ticker_visible = True
        self.th = TICKER_H  # current ticker height (depends on the monitor)
        self.first_run = False
        self.scale = 1.0

    def screens(self):
        return list(NSScreen.screens())

    def screen_index_at(self, x: float, y: float) -> int | None:
        for i, s in enumerate(self.screens()):
            f = s.frame()
            if f.origin.x <= x < f.origin.x + f.size.width and f.origin.y <= y < f.origin.y + f.size.height:
                return i
        return None

    def ticker_width(self, vf) -> float:
        """Width is a percentage of the monitor the ticker is on, so it fits every screen (or a small pill when collapsed)."""
        if self.prefs.get("collapsed"):
            return round(230 * self.th / TICKER_H)
        frac = float(self.prefs.get("width_frac") or 1.0)
        return max(360.0, min(vf.size.width, vf.size.width * frac))

    def set_collapsed(self, on: bool) -> None:
        """Collapse to a small pill (desktop stays clear) or expand back to the full ticker."""
        if bool(self.prefs.get("collapsed")) == on:
            return
        self.prefs["collapsed"] = on
        save_prefs(self.prefs)
        self.ticker_web.evaluateJavaScript_completionHandler_(f"window.__mitCollapsed && window.__mitCollapsed({'true' if on else 'false'})", None)
        if on:
            self.popup.orderOut_(None)
            f = self.ticker.frame()
            w = self.ticker_width(None)
            if self.prefs.get("mode") == "free":  # pill stays at the ticker's left end
                self.ticker.setFrame_display_(((f.origin.x, f.origin.y), (w, self.th)), True)
                self.prefs["free_origin"] = [f.origin.x, f.origin.y]
                save_prefs(self.prefs)
            else:
                self.place_ticker()
        else:
            self.refit()

    def set_width(self, frac: float) -> None:
        self.prefs["width_frac"] = max(0.25, min(1.0, frac))
        save_prefs(self.prefs)
        self.refit()

    def place_ticker(self, screen_idx: int | None = None, edge: str | None = None) -> None:
        """Docked mode: full (or chosen) width on the top/bottom edge. Free mode: exactly where the user left it."""
        scr = self.screens()
        if edge is None and screen_idx is None and self.prefs.get("mode") == "free" and self.prefs.get("free_origin"):
            x0, y0 = self.prefs["free_origin"]
            j = self.screen_index_at(x0 + 20, y0 + 10)
            if j is not None:
                self.apply_scale(scr[j].visibleFrame())
            x, y = self.prefs["free_origin"]
            i = self.screen_index_at(x + 20, y + self.th / 2)
            if i is not None:  # saved spot is still on a connected screen
                vf = scr[i].visibleFrame()
                w = self.ticker_width(vf)
                x = min(max(x, vf.origin.x), vf.origin.x + vf.size.width - w)
                y = min(max(y, vf.origin.y), vf.origin.y + vf.size.height - self.th)
                self.ticker.setFrame_display_(((x, y), (w, self.th)), True)
                self.prefs["screen"] = i
                return
        i = screen_idx if screen_idx is not None else self.prefs["screen"]
        i = i if 0 <= i < len(scr) else 0
        e = edge or self.prefs["edge"]
        vf = scr[i].visibleFrame()  # excludes menu bar and Dock
        self.apply_scale(vf)
        w = self.ticker_width(vf)
        x = vf.origin.x + (vf.size.width - w) / 2
        y = vf.origin.y if e == "bottom" else vf.origin.y + vf.size.height - self.th
        self.ticker.setFrame_display_(((x, y), (w, self.th)), True)
        self.prefs.update(screen=i, edge=e, mode="edge")
        save_prefs(self.prefs)

    def apply_scale(self, vf) -> None:
        """Ticker height and text follow the monitor size."""
        self.scale = scale_for(vf)
        user_h = self.prefs.get("height")
        self.th = int(user_h) if user_h else round(TICKER_H * self.scale)
        text_scale = self.th / TICKER_H  # text grows/shrinks with the line's thickness
        if self.ticker_web is not None:
            self.ticker_web.evaluateJavaScript_completionHandler_(f"window.__mitScale && window.__mitScale({text_scale:.3f})", None)

    def set_height(self, px: float) -> None:
        self.prefs["height"] = int(max(MIN_H, min(MAX_H, px)))
        save_prefs(self.prefs)
        f = self.ticker.frame()
        keep_top = self.prefs.get("mode") == "edge" and self.prefs.get("edge") == "top"
        top = f.origin.y + f.size.height
        if self.prefs.get("mode") == "edge":
            self.place_ticker()
        else:
            idx = self.screen_index_at(f.origin.x + 20, f.origin.y + f.size.height / 2)
            if idx is not None:
                self.apply_scale(self.screens()[idx].visibleFrame())
            y = top - self.th if keep_top else f.origin.y
            self.ticker.setFrame_display_(((f.origin.x, y), (f.size.width, self.th)), True)
            self.prefs["free_origin"] = [f.origin.x, y]
            save_prefs(self.prefs)

    def height_drag(self, edge: str) -> None:
        """Drag the top (or bottom) edge: the opposite edge stays put, the line gets thinner/thicker."""
        if self.dragging:
            return
        self.dragging = True
        f0 = self.ticker.frame()
        bottom, top = f0.origin.y, f0.origin.y + f0.size.height

        def loop():
            try:
                while NSEvent.pressedMouseButtons() & 1:
                    p = NSEvent.mouseLocation()
                    if edge == "top":
                        h = max(MIN_H, min(MAX_H, p.y - bottom)); y = bottom
                    else:
                        h = max(MIN_H, min(MAX_H, top - p.y)); y = top - h
                    AppHelper.callAfter(lambda h=h, y=y: self.ticker.setFrame_display_(((f0.origin.x, y), (f0.size.width, h)), True))
                    time.sleep(1 / 60)
                def done():
                    f = self.ticker.frame()
                    self.prefs["height"] = int(round(f.size.height))
                    if self.prefs.get("mode") == "edge":
                        self.place_ticker()
                    else:
                        self.prefs["free_origin"] = [f.origin.x, f.origin.y]
                        save_prefs(self.prefs)
                        self.apply_scale(self.screens()[self.prefs.get("screen", 0) if self.prefs.get("screen", 0) < len(self.screens()) else 0].visibleFrame())
                AppHelper.callAfter(done)
            except Exception:
                log_error("height_drag")
            finally:
                self.dragging = False
        threading.Thread(target=loop, daemon=True).start()

    def refit(self) -> None:
        """Monitors, resolution or the ticker's screen changed: re-fit width, height and position to that monitor."""
        if self.prefs.get("mode") == "free" and self.prefs.get("free_origin"):
            x, y = self.prefs["free_origin"]
            i = self.screen_index_at(x + 20, y + 10)
            if i is None:  # its screen is gone → dock to the main screen
                self.prefs["mode"] = "edge"
                self.place_ticker(0, self.prefs.get("edge", "bottom"))
                return
            vf = self.screens()[i].visibleFrame()
            self.apply_scale(vf)
            w = self.ticker_width(vf)
            x = min(max(x, vf.origin.x), vf.origin.x + vf.size.width - w)
            y = min(max(y, vf.origin.y), vf.origin.y + vf.size.height - self.th)
            self.ticker.setFrame_display_(((x, y), (w, self.th)), True)
            self.prefs.update(free_origin=[x, y], screen=i)
            save_prefs(self.prefs)
            return
        self.place_ticker()

    def open_popup(self, symbol: str, client_x: float) -> None:
        tf = self.ticker.frame()
        idx = self.screen_index_at(tf.origin.x + 20, tf.origin.y + self.th / 2)
        vf = self.screens()[idx if idx is not None else self.prefs["screen"]].visibleFrame()
        pw0, ph0 = popup_size(vf)
        if symbol == "__settings__":  # settings is a compact dialog, not a full report window
            pw0, ph0 = min(620.0, vf.size.width - 16), 600.0
        x = max(vf.origin.x + 8, min(vf.origin.x + vf.size.width - pw0 - 8, tf.origin.x + client_x - pw0 / 2))
        space_above = vf.origin.y + vf.size.height - (tf.origin.y + self.th) - 8
        space_below = tf.origin.y - vf.origin.y - 8
        if space_above >= space_below:   # ticker in the lower part → open upward
            ph = min(ph0, space_above - 8)
            y = tf.origin.y + self.th + 8
        else:                            # ticker in the upper part → open downward
            ph = min(ph0, space_below - 8)
            y = tf.origin.y - ph - 8
        pw = pw0
        self.popup.setFrame_display_(((x, y), (pw, ph)), True)
        self.popup.orderFrontRegardless()
        self.popup.makeKeyWindow()
        self.resume_ticker()  # the pointer has left the tape for the popup
        self.popup_web.evaluateJavaScript_completionHandler_(
            f"window.postMessage({{type:'mit-open',symbol:{json.dumps(symbol)}}}, location.origin)", None)
        layout = {"height": self.th, "width_frac": self.prefs.get("width_frac") or 1.0, "mode": self.prefs.get("mode"),
                  "edge": self.prefs.get("edge"), "login": login_enabled(), "first_run": symbol == "__settings__" and self.first_run}
        self.popup_web.evaluateJavaScript_completionHandler_(f"window.__mitLayout = {json.dumps(layout)}; window.dispatchEvent(new Event('mit-layout'))", None)

    def resume_ticker(self) -> None:
        self.ticker_web.evaluateJavaScript_completionHandler_("window.__mitResume && window.__mitResume()", None)

    def close_popup(self) -> None:
        self.popup.orderOut_(None)
        self.resume_ticker()

    def drag(self) -> None:
        """Move with the pointer. Crossing onto another monitor re-fits the ticker to that monitor at once."""
        if self.dragging:
            return
        self.dragging = True
        self.popup.orderOut_(None)
        start = NSEvent.mouseLocation()
        f0 = self.ticker.frame()
        frac_x = (start.x - f0.origin.x) / max(1.0, f0.size.width)  # where on the ticker it was grabbed
        off_y = start.y - f0.origin.y
        state = {"screen": self.screen_index_at(start.x, start.y)}

        def loop():
            try:
                while NSEvent.pressedMouseButtons() & 1:
                    p = NSEvent.mouseLocation()
                    AppHelper.callAfter(lambda p=p: self._drag_step(p, frac_x, off_y, state))
                    time.sleep(1 / 60)
                AppHelper.callAfter(self.finish_drag)
            except Exception:
                log_error("drag")
            finally:
                self.dragging = False
        threading.Thread(target=loop, daemon=True).start()

    def _drag_step(self, p, frac_x: float, off_y: float, state: dict) -> None:
        i = self.screen_index_at(p.x, p.y)
        if i is None:
            i = state["screen"] or 0
        vf = self.screens()[i].visibleFrame()
        if i != state["screen"]:  # pointer entered another monitor → size and text for that monitor
            state["screen"] = i
            self.apply_scale(vf)
        w = self.ticker_width(vf)
        x = min(max(p.x - frac_x * w, vf.origin.x), vf.origin.x + vf.size.width - w)
        y = min(max(p.y - off_y, vf.origin.y), vf.origin.y + vf.size.height - self.th)
        self.ticker.setFrame_display_(((x, y), (w, self.th)), True)

    def finish_drag(self) -> None:
        """The monitor is the one where the mouse was released (not where the ticker's middle happens to be)."""
        m = NSEvent.mouseLocation()
        i = self.screen_index_at(m.x, m.y)
        if i is None:
            f = self.ticker.frame()
            i = self.screen_index_at(f.origin.x + 20, f.origin.y + self.th / 2) or 0
        vf = self.screens()[i].visibleFrame()
        self.apply_scale(vf)
        f = self.ticker.frame()
        w = self.ticker_width(vf)
        x = min(max(f.origin.x, vf.origin.x), vf.origin.x + vf.size.width - w)
        y = min(max(f.origin.y, vf.origin.y), vf.origin.y + vf.size.height - self.th)
        self.ticker.setFrame_display_(((x, y), (w, self.th)), True)
        self.prefs.update(mode="free", free_origin=[x, y], screen=i)
        save_prefs(self.prefs)

    def toggle_ticker(self):
        self.ticker_visible = not self.ticker_visible
        if self.ticker_visible:
            self.ticker.orderFrontRegardless()
        else:
            self.ticker.orderOut_(None)


D = Desktop()


class ScreenWatcher(NSObject):
    def screensChanged_(self, _note):
        if D.dragging:  # mid-drag screen changes are handled by the drag itself
            return
        try:
            D.refit()
        except Exception:
            log_error("refit")


class MenuTarget(NSObject):
    def settings_(self, _):
        D.open_popup("__settings__", D.ticker.frame().size.width / 2)

    def toggle_(self, _):
        D.toggle_ticker()

    def collapse_(self, _):
        D.set_collapsed(not D.prefs.get("collapsed"))

    def dockBottom_(self, _):
        D.place_ticker(edge="bottom")

    def dockTop_(self, _):
        D.place_ticker(edge="top")

    def thinner_(self, _):
        D.set_height(D.th - 4)

    def thicker_(self, _):
        D.set_height(D.th + 4)

    def screen_(self, _):
        D.place_ticker((D.prefs["screen"] + 1) % len(D.screens()))

    def reload_(self, _):
        D.ticker_web.reload()

    def quit_(self, _):
        os._exit(0)


def build_menu_bar():
    item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    item.button().setTitle_("📈")
    item.button().setToolTip_("Market Intelligence Terminal")
    target = MenuTarget.alloc().init()
    menu = NSMenu.alloc().init()
    for title, sel in [("Settings / data source & API…", "settings:"), ("Collapse / expand ticker", "collapse:"),
                       ("Show / hide ticker", "toggle:"), (None, None),
                       ("Dock ticker to bottom edge", "dockBottom:"), ("Dock ticker to top edge", "dockTop:"),
                       ("Move ticker to next screen", "screen:"), (None, None),
                       ("Ticker thinner", "thinner:"), ("Ticker thicker", "thicker:"),
                       (None, None), ("Reload ticker", "reload:"), ("Quit Market Terminal", "quit:")]:
        if title is None:
            menu.addItem_(NSMenuItem.separatorItem())
            continue
        mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, sel, "")
        mi.setTarget_(target)
        menu.addItem_(mi)
    item.setMenu_(menu)
    D._menu_refs = (item, target, menu)  # keep references alive


def start_server():
    if not (DIST / "ticker.html").exists():
        sys.exit(f"UI not built: run `npm run build` in {DIST.parent}")
    api_app.mount("/ui", StaticFiles(directory=str(DIST), html=True), name="ui")
    server = uvicorn.Server(uvicorn.Config(api_app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(150):
        try:
            if httpx.get(f"{BASE}/api/status", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    sys.exit("analytics service did not start")


def diagnostics():
    """Writes ~/.market-terminal/diag.json every 3 s (window state) for troubleshooting."""
    while True:
        time.sleep(3)

        def snap():
            try:
                out = {}
                for name, ns in (("ticker", D.ticker), ("popup", D.popup)):
                    f = ns.frame()
                    out[name] = {"visible": bool(ns.isVisible()), "on_active_space": bool(ns.isOnActiveSpace()),
                                 "level": int(ns.level()), "frame": [f.origin.x, f.origin.y, f.size.width, f.size.height]}
                out["ticker_url"] = str(D.ticker_web.URL())
                from app.main import HUB
                out["feed"] = {"mode": HUB.mode, "symbols": len(HUB.symbols()), "quotes": len(HUB.latest),
                               "last_tick_age_s": round(time.time() - HUB.last_tick, 2) if HUB.last_tick else None,
                               "ticks_last_10s": sum(1 for t in HUB.tick_times if time.time() - t < 10),
                               "per_symbol_ticks_10s": dict(sorted(((k, sum(1 for t in v if time.time() - t < 10)) for k, v in HUB.sym_ticks.items()), key=lambda kv: -kv[1])),
                               "per_symbol_price_changes_10s": dict(sorted(((k, sum(1 for t in v if time.time() - t < 10)) for k, v in HUB.sym_changes.items()), key=lambda kv: -kv[1]))}
                out["ticker_loading"] = bool(D.ticker_web.isLoading())
                (STATE / "diag.json").write_text(json.dumps(out, indent=1))
            except Exception:
                log_error("diagnostics")
        AppHelper.callAfter(snap)


def single_instance() -> None:
    pid_file = STATE / "desktop.pid"
    STATE.mkdir(parents=True, exist_ok=True)
    try:
        old = int(pid_file.read_text().strip())
        if old != os.getpid():
            os.kill(old, 15)  # stop a previous copy so only one ticker runs
            time.sleep(1.0)
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        pass
    pid_file.write_text(str(os.getpid()))


def main():
    if FROZEN:
        single_instance()
    start_server()
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # accessory: no Dock icon; required to appear over full-screen apps
    bridge = Bridge.alloc().init()
    D._bridge = bridge
    D.ticker, D.ticker_web = make_panel(((0, 0), (1200, TICKER_H)), STATUS_LEVEL, f"{BASE}/ui/ticker.html?native=1", bridge)
    D.popup, D.popup_web = make_panel(((0, 0), (POPUP_W, POPUP_H)), STATUS_LEVEL + 1, f"{BASE}/ui/popup.html?native=1", bridge,
                                      bg=(0.043, 0.055, 0.075))
    build_menu_bar()
    from Foundation import NSNotificationCenter
    D._screen_watcher = ScreenWatcher.alloc().init()
    NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        D._screen_watcher, "screensChanged:", "NSApplicationDidChangeScreenParametersNotification", None)
    NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        D._screen_watcher, "screensChanged:", "NSWindowDidChangeScreenNotification", D.ticker)
    D.place_ticker()
    D.ticker.orderFrontRegardless()
    if needs_onboarding() and not D.prefs.get("onboarded"):  # first launch without broker details: show the guide
        D.first_run = True
        D.prefs["onboarded"] = True
        save_prefs(D.prefs)
        AppHelper.callLater(4.0, lambda: D.open_popup("__settings__", D.ticker.frame().size.width / 2))
    threading.Thread(target=diagnostics, daemon=True).start()
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error("main")
        raise
