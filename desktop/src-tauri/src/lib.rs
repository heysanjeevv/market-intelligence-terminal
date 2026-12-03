//! Desktop shell: ticker window placement, tray, autostart, sidecar lifecycle, keychain.
//!
//! NOTE: written against the Tauri 2 API but NOT compiled in the environment where it was authored
//! (no Rust toolchain). Run `cargo check` in src-tauri first and expect minor API fixes.

use std::sync::Mutex;

use rand::{distributions::Alphanumeric, Rng};
use serde::Serialize;
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::TrayIconBuilder,
    AppHandle, Emitter, Manager, PhysicalPosition, PhysicalSize, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder,
};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_shell::{process::CommandChild, ShellExt};

const KEYCHAIN_SERVICE: &str = "market-intelligence-terminal";
const API_PORT: u16 = 8765;

#[derive(Clone, Serialize)]
struct ApiConfig {
    base: String,
    token: String,
}

struct AppState {
    api: ApiConfig,
    sidecar: Mutex<Option<CommandChild>>,
    ticker_monitor: Mutex<usize>,
    ticker_position: Mutex<String>,
    ticker_height: Mutex<f64>,
    move_gen: std::sync::atomic::AtomicU64,
}

/// Bearer token + base URL for the local analytics service. The token is random per launch and
/// only ever lives in memory; the WebView never sees provider secrets.
#[tauri::command]
fn api_config(state: State<AppState>) -> ApiConfig {
    state.api.clone()
}

#[tauri::command]
fn show_main_window(app: AppHandle) -> Result<(), String> {
    let w = app.get_webview_window("main").ok_or("main window missing")?;
    w.show().map_err(|e| e.to_string())?;
    w.unminimize().ok();
    w.set_focus().map_err(|e| e.to_string())
}

#[tauri::command]
fn toggle_ticker(app: AppHandle) -> Result<bool, String> {
    let t = app.get_webview_window("ticker").ok_or("ticker window missing")?;
    let visible = t.is_visible().unwrap_or(false);
    if visible { t.hide() } else { t.show() }.map_err(|e| e.to_string())?;
    Ok(!visible)
}

/// Place the ticker across the full width of a monitor, at its top or bottom edge.
/// Uses the monitor's *work area* so it sits above the Dock/taskbar rather than under it.
#[tauri::command]
fn set_ticker_position(app: AppHandle, state: State<AppState>, position: String, monitor: usize, height: f64) -> Result<(), String> {
    *state.ticker_monitor.lock().unwrap() = monitor;
    *state.ticker_position.lock().unwrap() = position.clone();
    *state.ticker_height.lock().unwrap() = height;
    let t = app.get_webview_window("ticker").ok_or("ticker window missing")?;
    place_ticker(&t, monitor, &position, height)
}

fn place_ticker(t: &WebviewWindow, monitor: usize, position: &str, height_css: f64) -> Result<(), String> {
    let monitors = t.available_monitors().map_err(|e| e.to_string())?;
    let m = monitors.get(monitor).or_else(|| monitors.first()).ok_or("no monitor")?;
    let scale = m.scale_factor();
    let area = m.work_area(); // physical pixels, excludes macOS menu bar / Dock and Windows taskbar
    let h = (height_css * scale).round() as u32;
    let y = if position == "top" { area.position.y } else { area.position.y + area.size.height as i32 - h as i32 };
    t.set_size(PhysicalSize::new(area.size.width, h)).map_err(|e| e.to_string())?;
    t.set_position(PhysicalPosition::new(area.position.x, y)).map_err(|e| e.to_string())?;
    t.set_always_on_top(true).ok();
    t.set_visible_on_all_workspaces(true).ok();
    pin_everywhere(t);
    Ok(())
}

const POPUP_W: f64 = 1000.0;
const POPUP_H: f64 = 660.0;

fn url_component(s: &str) -> String {
    s.bytes().map(|b| match b {
        b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' => (b as char).to_string(),
        _ => format!("%{b:02X}"),
    }).collect()
}

/// Click on a ticker item → show the stock popup just above (or below, for a top-edge ticker) the
/// tape, horizontally centred on the click and clamped to the ticker's monitor. One popup window is
/// reused; it hides when it loses focus or on Esc. Async because creating windows from a sync
/// command can deadlock on Windows.
#[tauri::command]
async fn open_popup(app: AppHandle, state: State<'_, AppState>, symbol: String, x: f64) -> Result<(), String> {
    let ticker = app.get_webview_window("ticker").ok_or("ticker window missing")?;
    let popup = match app.get_webview_window("popup") {
        Some(w) => w,
        None => WebviewWindowBuilder::new(&app, "popup", WebviewUrl::App(format!("popup.html?symbol={}", url_component(&symbol)).into()))
            .title(&symbol)
            .inner_size(POPUP_W, POPUP_H)
            .min_inner_size(760.0, 520.0)
            .decorations(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .visible_on_all_workspaces(true)
            .visible(false)
            .build()
            .map_err(|e| e.to_string())?,
    };
    let scale = ticker.scale_factor().map_err(|e| e.to_string())?;
    let tpos = ticker.outer_position().map_err(|e| e.to_string())?;
    let tsize = ticker.outer_size().map_err(|e| e.to_string())?;
    let pw = (POPUP_W * scale) as i32;
    let ph = (POPUP_H * scale) as i32;
    let click = tpos.x + (x * scale) as i32;
    let max_left = (tpos.x + tsize.width as i32 - pw).max(tpos.x);
    let left = (click - pw / 2).clamp(tpos.x, max_left);
    let top_edge = *state.ticker_position.lock().unwrap() == "top";
    let gap = (8.0 * scale) as i32;
    let y = if top_edge { tpos.y + tsize.height as i32 + gap } else { tpos.y - ph - gap };
    popup.set_position(PhysicalPosition::new(left, y)).map_err(|e| e.to_string())?;
    let p2 = popup.clone();
    app.run_on_main_thread(move || pin_everywhere(&p2)).ok();
    popup.show().map_err(|e| e.to_string())?;
    popup.set_focus().ok();
    app.emit_to("popup", "open-symbol", symbol).map_err(|e| e.to_string())
}

/// Keep a window above every other window, on every Space, and over full-screen apps.
/// macOS: NSWindowCollectionBehavior canJoinAllSpaces | stationary | ignoresCycle | fullScreenAuxiliary,
/// window level NSStatusWindowLevel (25). Must run on the main thread.
#[cfg(target_os = "macos")]
fn pin_everywhere(w: &WebviewWindow) {
    use objc::{msg_send, runtime::Object, sel, sel_impl};
    if let Ok(ns) = w.ns_window() {
        let ns = ns as *mut Object;
        let behavior: u64 = (1 << 0) | (1 << 4) | (1 << 6) | (1 << 8);
        unsafe {
            let _: () = msg_send![ns, setCollectionBehavior: behavior];
            let _: () = msg_send![ns, setLevel: 25i64];
        }
    }
}
#[cfg(not(target_os = "macos"))]
fn pin_everywhere(w: &WebviewWindow) {
    let _ = w.set_always_on_top(true); // Windows: topmost; reserving space needs an AppBar (not implemented)
}

/// After the user drags the ticker, snap it full-width to the nearest top/bottom edge of the
/// monitor its centre is on. Debounced: runs 250 ms after the last Moved event.
fn schedule_snap(app: &AppHandle) {
    let st = app.state::<AppState>();
    let gen = st.move_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst) + 1;
    let app = app.clone();
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_millis(250));
        let st = app.state::<AppState>();
        if st.move_gen.load(std::sync::atomic::Ordering::SeqCst) != gen { return; }
        let Some(t) = app.get_webview_window("ticker") else { return };
        let (Ok(pos), Ok(size), Ok(mons)) = (t.outer_position(), t.outer_size(), t.available_monitors()) else { return };
        let cx = pos.x + size.width as i32 / 2;
        let cy = pos.y + size.height as i32 / 2;
        let idx = mons.iter().position(|m| {
            let (p, s) = (m.position(), m.size());
            cx >= p.x && cx < p.x + s.width as i32 && cy >= p.y && cy < p.y + s.height as i32
        }).unwrap_or(0);
        let m = &mons[idx];
        let edge = if cy < m.position().y + m.size().height as i32 / 2 { "top" } else { "bottom" };
        let target_y = if edge == "top" { m.work_area().position.y } else { m.work_area().position.y + m.work_area().size.height as i32 - size.height as i32 };
        if pos.y == target_y && pos.x == m.work_area().position.x { return; } // already snapped (avoids a Moved loop)
        *st.ticker_monitor.lock().unwrap() = idx;
        *st.ticker_position.lock().unwrap() = edge.to_string();
        let h = *st.ticker_height.lock().unwrap();
        let t2 = t.clone();
        let _ = app.run_on_main_thread(move || { let _ = place_ticker(&t2, idx, edge, h); pin_everywhere(&t2); });
    });
}

/// Store a provider secret in the OS keychain. There is deliberately no "get" command: secrets
/// are read only by the analytics sidecar (Python `keyring`), never returned to the WebView.
#[tauri::command]
fn keychain_set(name: String, value: String) -> Result<(), String> {
    let allowed = ["kite_api_key", "kite_api_secret", "kite_access_token"];
    if !allowed.contains(&name.as_str()) {
        return Err("unknown secret name".into());
    }
    keyring::Entry::new(KEYCHAIN_SERVICE, &name)
        .and_then(|e| e.set_password(&value))
        .map_err(|e| e.to_string())
}

fn spawn_sidecar(app: &AppHandle, token: &str) -> Result<CommandChild, String> {
    let (mut rx, child) = app
        .shell()
        .sidecar("mit-analytics")
        .map_err(|e| e.to_string())?
        .env("MIT_API_TOKEN", token)
        .env("MIT_HOST", "127.0.0.1")
        .env("MIT_PORT", API_PORT.to_string())
        .spawn()
        .map_err(|e| e.to_string())?;
    // forward sidecar logs (structured JSON lines) to the shell's stdout
    tauri::async_runtime::spawn(async move {
        use tauri_plugin_shell::process::CommandEvent;
        while let Some(ev) = rx.recv().await {
            match ev {
                CommandEvent::Stdout(l) | CommandEvent::Stderr(l) => println!("[analytics] {}", String::from_utf8_lossy(&l).trim_end()),
                CommandEvent::Terminated(p) => eprintln!("[analytics] exited: {:?}", p.code),
                _ => {}
            }
        }
    });
    Ok(child)
}

pub fn run() {
    // In development, run the backend yourself (`uvicorn app.main:app`) and export MIT_API_TOKEN;
    // the shell then attaches instead of spawning the sidecar.
    let dev_token = std::env::var("MIT_API_TOKEN").ok();
    let token = dev_token.clone().unwrap_or_else(|| rand::thread_rng().sample_iter(&Alphanumeric).take(40).map(char::from).collect());

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            let _ = show_main_window(app.clone());
        }))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, None))
        .manage(AppState {
            api: ApiConfig { base: format!("http://127.0.0.1:{API_PORT}"), token: token.clone() },
            sidecar: Mutex::new(None),
            ticker_monitor: Mutex::new(0),
            ticker_position: Mutex::new("bottom".into()),
            ticker_height: Mutex::new(40.0),
            move_gen: std::sync::atomic::AtomicU64::new(0),
        })
        .invoke_handler(tauri::generate_handler![api_config, show_main_window, toggle_ticker, set_ticker_position, keychain_set, open_popup])
        .setup(move |app| {
            let handle = app.handle().clone();
            if dev_token.is_none() {
                match spawn_sidecar(&handle, &token) {
                    Ok(child) => *app.state::<AppState>().sidecar.lock().unwrap() = Some(child),
                    Err(e) => eprintln!("failed to start analytics sidecar: {e}"),
                }
            }

            if let Some(t) = app.get_webview_window("ticker") {
                place_ticker(&t, 0, "bottom", 40.0).ok();
                t.show().ok();
            }

            // ---- tray ----
            let toggle = MenuItem::with_id(app, "toggle", "Show / hide ticker", true, None::<&str>)?;
            let next = MenuItem::with_id(app, "next_monitor", "Move ticker to next monitor", true, None::<&str>)?;
            let edge = MenuItem::with_id(app, "edge", "Ticker: top / bottom edge", true, None::<&str>)?;
            let open = MenuItem::with_id(app, "open", "Open full terminal (optional)", true, None::<&str>)?;
            let settings = MenuItem::with_id(app, "settings", "Settings / data source & API…", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let sep = PredefinedMenuItem::separator(app)?;
            let menu = Menu::with_items(app, &[&settings, &toggle, &next, &edge, &open, &sep, &quit])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().cloned().expect("bundle icon"))
                .tooltip("Market Intelligence Terminal")
                .menu(&menu)
                .on_menu_event(|app, ev| {
                    let st = app.state::<AppState>();
                    match ev.id.as_ref() {
                        "toggle" => { let _ = toggle_ticker(app.clone()); }
                        // the ticker window opens the popup in settings mode (same path as right-click)
                        "settings" => { let _ = app.emit_to("ticker", "open-settings", ()); }
                        "open" => { let _ = show_main_window(app.clone()); }
                        "next_monitor" | "edge" => {
                            if let Some(t) = app.get_webview_window("ticker") {
                                let count = t.available_monitors().map(|m| m.len()).unwrap_or(1).max(1);
                                let mut mon = st.ticker_monitor.lock().unwrap();
                                let mut pos = st.ticker_position.lock().unwrap();
                                if ev.id.as_ref() == "next_monitor" { *mon = (*mon + 1) % count; }
                                else { *pos = if *pos == "top" { "bottom".into() } else { "top".into() }; }
                                let h = *st.ticker_height.lock().unwrap();
                                place_ticker(&t, *mon, &pos, h).ok();
                            }
                        }
                        "quit" => {
                            if let Some(child) = st.sidecar.lock().unwrap().take() { let _ = child.kill(); }
                            app.exit(0);
                        }
                        _ => {}
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| match event {
            // Closing the optional full terminal hides it; the ticker and tray keep running.
            tauri::WindowEvent::CloseRequested { api, .. } if window.label() == "main" || window.label() == "popup" => {
                api.prevent_close();
                let _ = window.hide();
            }
            // User dragged the ticker by its handle → snap to nearest edge when they let go.
            tauri::WindowEvent::Moved(_) if window.label() == "ticker" => schedule_snap(window.app_handle()),
            // Popup behaves like a popover: clicking anywhere else dismisses it.
            tauri::WindowEvent::Focused(false) if window.label() == "popup" => {
                let _ = window.hide();
            }
            _ => {}
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
