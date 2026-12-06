use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem, Submenu},
    AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder,
};

struct EngineState {
    child: Mutex<Option<Child>>,
    port: Mutex<u16>,
    project_dir: Mutex<PathBuf>,
}

fn project_dir() -> PathBuf {
    if let Ok(dir) = std::env::var("AUTOBIZ_PROJECT_DIR") {
        return PathBuf::from(dir);
    }
    // desktop/src-tauri -> desktop -> autobusiness
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(|p| p.parent())
        .map(|p| p.to_path_buf())
        .unwrap_or_else(|| PathBuf::from("."))
}

fn free_port(preferred: u16) -> u16 {
    for port in preferred..preferred + 40 {
        if std::net::TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return port;
        }
    }
    preferred
}

fn wait_for_port(port: u16, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            return true;
        }
        thread::sleep(Duration::from_millis(150));
    }
    false
}

fn spawn_engine(project: &PathBuf, port: u16) -> Result<Child, String> {
    let engine_env = std::env::var("AUTOBIZ_ENGINE").ok();
    let mut cmd = if let Some(path) = engine_env {
        Command::new(path)
    } else {
        let local = project.join("dist").join(if cfg!(windows) {
            "autobiz-engine.exe"
        } else {
            "autobiz-engine"
        });
        if local.exists() {
            Command::new(local)
        } else {
            let mut c = Command::new("uv");
            c.args(["run", "python", "app.py"]);
            c
        }
    };

    cmd.current_dir(project)
        .env("AUTOBIZ_NO_BROWSER", "1")
        .env("PORT", port.to_string())
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start AutoBiz engine: {e}"))
}

fn open_url(app: &AppHandle, path: &str) {
    let port = *app.state::<EngineState>().port.lock().unwrap();
    let url = format!("http://127.0.0.1:{port}{path}");
    if let Some(win) = app.get_webview_window("main") {
        let _ = win.eval(&format!("window.location.href = {url:?}"));
    }
}

fn open_data_folder(app: &AppHandle) {
    let project = app.state::<EngineState>().project_dir.lock().unwrap().clone();
    let runs = project.join("runs");
    let target = if runs.exists() { runs } else { project };
    let _ = open::that(target);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let project = project_dir();
    let port = free_port(7860);
    let child = spawn_engine(&project, port).expect("AutoBiz engine failed to start");
    if !wait_for_port(port, Duration::from_secs(30)) {
        panic!("AutoBiz engine did not become ready on port {port}");
    }

    let state = EngineState {
        child: Mutex::new(Some(child)),
        port: Mutex::new(port),
        project_dir: Mutex::new(project),
    };

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(state)
        .setup(|app| {
            let handle = app.handle().clone();
            let port = *handle.state::<EngineState>().port.lock().unwrap();

            let dashboard = MenuItem::with_id(app, "dashboard", "Dashboard", true, None::<&str>)?;
            let settings = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
            let memory = MenuItem::with_id(app, "memory", "Memory", true, None::<&str>)?;
            let open_data =
                MenuItem::with_id(app, "open_data", "Open Data Folder", true, None::<&str>)?;
            let sep = PredefinedMenuItem::separator(app)?;
            let quit = PredefinedMenuItem::quit(app, Some("Quit AutoBiz"))?;

            let file_menu = Submenu::with_items(
                app,
                "File",
                true,
                &[&dashboard, &settings, &memory, &sep, &open_data, &quit],
            )?;
            let menu = Menu::with_items(app, &[&file_menu])?;
            app.set_menu(menu)?;

            app.on_menu_event(move |app, event| match event.id().as_ref() {
                "dashboard" => open_url(app, "/dashboard"),
                "settings" => open_url(app, "/settings"),
                "memory" => open_url(app, "/memory"),
                "open_data" => open_data_folder(app),
                _ => {}
            });

            let url = format!("http://127.0.0.1:{port}/");
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url.parse().unwrap()))
                .title("AutoBiz")
                .inner_size(1280.0, 860.0)
                .min_inner_size(960.0, 640.0)
                .build()?;

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building AutoBiz")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                if let Some(mut child) = app_handle
                    .state::<EngineState>()
                    .child
                    .lock()
                    .unwrap()
                    .take()
                {
                    let _ = child.kill();
                }
            }
        });
}
