//! StereoBridge desktop client (Windows, Tauri 2 + WebView2).
//!
//! The client is deliberately thin.  All audio work stays in the Python service (server.py): this shell
//! starts it as a child process, watches it, and tells the page (the same React front end a phone opens
//! in its browser) on which port it listens and what the pairing code is.  The page then joins over the
//! ordinary websocket as the control panel.  Phones keep using their browser; nothing changes for them.
//!
//! Where the service comes from, first match wins:
//!   1. STEREOBRIDGE_SERVER       a StereoBridge.exe (release build) or a server.py
//!   2. next to this program      StereoBridge.exe / stereobridge-server.exe (also in .\server\); the
//!                                installer from `build-release.ps1 -Desktop` puts stereobridge-server.exe there
//!   3. a source checkout         server.py in a folder above this program or the working directory,
//!                                run with STEREOBRIDGE_PYTHON, its .venv, `py -3` or `python`
//! A service that already answers on the port is used as it is (and left running on exit).
//!
//! For development and tests: STEREOBRIDGE_PORT (default 8765), STEREOBRIDGE_HOST (default 0.0.0.0, so
//! phones can reach it) and STEREOBRIDGE_SERVER_ARGS (extra arguments, e.g. "--demo4 --no-persist --pin 123456").
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent, State};

const DEFAULT_PORT: u16 = 8765;
const LOG_LINES: usize = 400;
const START_TIMEOUT: Duration = Duration::from_secs(30);

#[derive(Clone, Serialize)]
struct Status {
    /// starting | running | failed | stopped
    phase: &'static str,
    /// false: a service that was already running, not started (and not stopped) by this program
    managed: bool,
    port: u16,
    pin: Option<String>,
    error: Option<String>,
}

struct Inner {
    status: Status,
    child: Option<Child>,
    log: VecDeque<String>,
    /// bumped on every (re)start, so threads watching an older child stop reporting
    generation: u64,
    job: Option<job::Job>,
    quitting: bool,
}
type Shared = Arc<Mutex<Inner>>;

struct Launch {
    program: PathBuf,
    args: Vec<String>,
    /// where the service keeps stereobridge-pin.txt and its settings (APP_DIR in server.py)
    dir: PathBuf,
}

// ---------------------------------------------------------------- finding the service
fn is_file(p: &Path) -> bool {
    p.is_file()
}

fn python_for(dir: &Path) -> (PathBuf, Vec<String>) {
    if let Ok(p) = std::env::var("STEREOBRIDGE_PYTHON") {
        if is_file(Path::new(&p)) {
            return (PathBuf::from(p), vec![]);
        }
    }
    let venv = dir.join(".venv").join("Scripts").join("python.exe");
    if is_file(&venv) {
        return (venv, vec![]);
    }
    // the Python launcher is installed with python.org builds; plain `python` is the last resort
    if Command::new("py").arg("-3").arg("--version").stdout(Stdio::null()).stderr(Stdio::null()).no_window().status().map(|s| s.success()).unwrap_or(false) {
        return (PathBuf::from("py"), vec!["-3".into()]);
    }
    (PathBuf::from("python"), vec![])
}

fn launch_for(path: &Path) -> Option<Launch> {
    if !is_file(path) {
        return None;
    }
    let dir = path.parent()?.to_path_buf();
    if path.extension().map(|e| e.eq_ignore_ascii_case("py")).unwrap_or(false) {
        let (program, mut args) = python_for(&dir);
        args.extend(["-u".to_string(), path.to_string_lossy().into_owned()]);
        Some(Launch { program, args, dir })
    } else {
        Some(Launch { program: path.to_path_buf(), args: vec![], dir })
    }
}

fn find_server() -> Result<Launch, String> {
    if let Ok(p) = std::env::var("STEREOBRIDGE_SERVER") {
        return launch_for(Path::new(&p)).ok_or_else(|| format!("STEREOBRIDGE_SERVER points at a file that does not exist: {p}"));
    }
    let exe_dir = std::env::current_exe().ok().and_then(|p| p.parent().map(Path::to_path_buf));
    if let Some(dir) = &exe_dir {
        for rel in ["StereoBridge.exe", "stereobridge-server.exe", "server/StereoBridge.exe", "server/stereobridge-server.exe"] {
            if let Some(l) = launch_for(&dir.join(rel)) {
                return Ok(l);
            }
        }
    }
    let mut starts: Vec<PathBuf> = exe_dir.into_iter().collect();
    if let Ok(cwd) = std::env::current_dir() {
        starts.push(cwd);
    }
    for start in starts {
        for dir in start.ancestors().take(8) {
            if is_file(&dir.join("server.py")) && is_file(&dir.join("surround.py")) {
                if let Some(l) = launch_for(&dir.join("server.py")) {
                    return Ok(l);
                }
            }
        }
    }
    Err("Could not find the StereoBridge audio service. Put StereoBridge.exe next to this program, or set STEREOBRIDGE_SERVER to its path (a StereoBridge.exe or a server.py).".into())
}

fn port() -> u16 {
    std::env::var("STEREOBRIDGE_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(DEFAULT_PORT)
}

fn host() -> String {
    std::env::var("STEREOBRIDGE_HOST").ok().filter(|h| !h.trim().is_empty()).unwrap_or_else(|| "0.0.0.0".into())
}

fn extra_args() -> Vec<String> {
    std::env::var("STEREOBRIDGE_SERVER_ARGS").map(|a| a.split_whitespace().map(str::to_string).collect()).unwrap_or_default()
}

fn valid_pin(pin: &str) -> Option<String> {
    (pin.len() == 6 && pin.bytes().all(|b| b.is_ascii_digit())).then(|| pin.to_string())
}

/// The pairing code of a service started here: `--pin` if it was given one, else the file it keeps.
fn read_pin(dir: &Path) -> Option<String> {
    let extra = extra_args();
    if let Some(i) = extra.iter().position(|a| a == "--pin") {
        if let Some(pin) = extra.get(i + 1).and_then(|p| valid_pin(p)) {
            return Some(pin);
        }
    }
    let text = std::fs::read_to_string(dir.join("stereobridge-pin.txt")).ok()?;
    valid_pin(text.trim())
}

/// Is a StereoBridge service answering on this port?  (GET /health, see server.py.)
fn healthy(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(400)) else {
        return false;
    };
    let _ = s.set_read_timeout(Some(Duration::from_millis(900)));
    let _ = s.set_write_timeout(Some(Duration::from_millis(400)));
    if s.write_all(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").is_err() {
        return false;
    }
    let mut buf = Vec::new();
    let _ = s.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf);
    text.starts_with("HTTP/1.") && text.contains(" 200 ") && text.contains("\"packets_captured\"")
}

// ---------------------------------------------------------------- state shared with the page
fn publish(app: &AppHandle, shared: &Shared, change: impl FnOnce(&mut Status)) {
    let status = {
        let mut g = shared.lock().unwrap();
        change(&mut g.status);
        g.status.clone()
    };
    let _ = app.emit("server-status", status);
}

fn log_line(app: &AppHandle, shared: &Shared, line: String) {
    // the console QR code is drawn with block characters; the window has its own
    if line.chars().any(|c| matches!(c, '\u{2580}'..='\u{259F}')) {
        return;
    }
    {
        let mut g = shared.lock().unwrap();
        if g.log.len() >= LOG_LINES {
            g.log.pop_front();
        }
        g.log.push_back(line.clone());
    }
    let _ = app.emit("server-log", line);
}

/// A line of the service's output as text.  server.py run from source prints UTF-8 (PYTHONUTF8, see
/// start_server); a packaged StereoBridge.exe ignores the PYTHON* variables and prints in the system code page.
fn decode(raw: &[u8]) -> String {
    match std::str::from_utf8(raw) {
        Ok(text) => text.to_string(),
        Err(_) => from_code_page(raw).unwrap_or_else(|| String::from_utf8_lossy(raw).into_owned()),
    }
}

fn pipe_lines(app: AppHandle, shared: Shared, stream: impl Read + Send + 'static) {
    thread::spawn(move || {
        let mut reader = BufReader::new(stream);
        let mut raw = Vec::new();
        loop {
            raw.clear();
            match reader.read_until(b'\n', &mut raw) {
                Ok(0) | Err(_) => break,
                Ok(_) => log_line(&app, &shared, decode(&raw).trim_end().to_string()),
            }
        }
    });
}

// ---------------------------------------------------------------- starting and stopping
fn stop_child(shared: &Shared) {
    let (child, job) = {
        let mut g = shared.lock().unwrap();
        g.generation += 1;
        (g.child.take(), g.job.take())
    };
    if let Some(mut c) = child {
        let _ = c.kill();
        let _ = c.wait();
    }
    drop(job); // closing the job ends whatever the service itself started (a PyInstaller build is two processes)
}

fn start_server(app: AppHandle, shared: Shared) {
    stop_child(&shared);
    let generation = shared.lock().unwrap().generation;
    let port = port();
    publish(&app, &shared, |s| *s = Status { phase: "starting", managed: true, port, pin: None, error: None });

    thread::spawn(move || {
        let launch = find_server();
        // Somebody already runs the service (a console window, an earlier instance): use it, do not own it.
        if healthy(port) {
            let pin = launch.as_ref().ok().and_then(|l| read_pin(&l.dir));
            publish(&app, &shared, |s| *s = Status { phase: "running", managed: false, port, pin, error: None });
            return;
        }
        let launch = match launch {
            Ok(l) => l,
            Err(e) => {
                log_line(&app, &shared, e.clone());
                publish(&app, &shared, |s| { s.phase = "failed"; s.error = Some(e); });
                return;
            }
        };
        let mut args = launch.args.clone();
        args.extend(["--host".to_string(), host(), "--port".to_string(), port.to_string()]);
        args.extend(extra_args());
        log_line(&app, &shared, format!("> {} {}", launch.program.display(), args.join(" ")));
        let mut cmd = Command::new(&launch.program);
        cmd.args(&args)
            .current_dir(&launch.dir)
            .env("PYTHONUNBUFFERED", "1")
            .env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .no_window();
        let mut child = match cmd.spawn() {
            Ok(c) => c,
            Err(e) => {
                let msg = format!("Could not start {}: {e}", launch.program.display());
                log_line(&app, &shared, msg.clone());
                publish(&app, &shared, |s| { s.phase = "failed"; s.error = Some(msg); });
                return;
            }
        };
        let job = job::Job::new();
        if let Some(j) = &job {
            j.assign(&child);
        }
        if let Some(out) = child.stdout.take() {
            pipe_lines(app.clone(), shared.clone(), out);
        }
        if let Some(err) = child.stderr.take() {
            pipe_lines(app.clone(), shared.clone(), err);
        }
        {
            let mut g = shared.lock().unwrap();
            if g.generation != generation || g.quitting {
                drop(g);
                let _ = child.kill();
                return;
            }
            g.child = Some(child);
            g.job = job;
        }

        // Wait until it answers, then keep an eye on it for as long as it is ours.
        let began = Instant::now();
        let mut up = false;
        loop {
            thread::sleep(Duration::from_millis(if up { 1000 } else { 250 }));
            let exited = {
                let mut g = shared.lock().unwrap();
                if g.generation != generation || g.quitting {
                    return;
                }
                match g.child.as_mut().map(|c| c.try_wait()) {
                    Some(Ok(Some(code))) => Some(code.to_string()),
                    Some(Ok(None)) => None,
                    _ => Some("unknown".into()),
                }
            };
            if let Some(code) = exited {
                let tail = {
                    let g = shared.lock().unwrap();
                    g.log.iter().rev().take(6).rev().cloned().collect::<Vec<_>>().join("\n")
                };
                let msg = if tail.is_empty() { format!("The audio service stopped ({code}).") } else { format!("The audio service stopped ({code}).\n{tail}") };
                publish(&app, &shared, |s| { s.phase = "failed"; s.error = Some(msg); });
                return;
            }
            if !up {
                if healthy(port) {
                    up = true;
                    let pin = read_pin(&launch.dir);
                    publish(&app, &shared, |s| { s.phase = "running"; s.pin = pin; s.error = None; });
                } else if began.elapsed() > START_TIMEOUT {
                    publish(&app, &shared, |s| {
                        s.phase = "failed";
                        s.error = Some(format!("The audio service did not answer on port {port} within {} seconds.", START_TIMEOUT.as_secs()));
                    });
                    return;
                }
            }
        }
    });
}

// ---------------------------------------------------------------- commands the page calls
#[tauri::command]
fn server_status(state: State<'_, Shared>) -> Status {
    state.lock().unwrap().status.clone()
}

#[tauri::command]
fn server_log(state: State<'_, Shared>) -> Vec<String> {
    state.lock().unwrap().log.iter().cloned().collect()
}

#[tauri::command]
fn restart_server(app: AppHandle, state: State<'_, Shared>) -> Status {
    start_server(app, state.inner().clone());
    state.lock().unwrap().status.clone()
}

fn main() {
    let shared: Shared = Arc::new(Mutex::new(Inner {
        status: Status { phase: "starting", managed: true, port: port(), pin: None, error: None },
        child: None,
        log: VecDeque::new(),
        generation: 0,
        job: None,
        quitting: false,
    }));
    let app = tauri::Builder::default()
        .manage(shared.clone())
        .invoke_handler(tauri::generate_handler![server_status, server_log, restart_server])
        .setup(|app| {
            let shared = app.state::<Shared>().inner().clone();
            start_server(app.handle().clone(), shared);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("could not start the StereoBridge window");
    app.run(move |_, event| {
        if let RunEvent::Exit = event {
            shared.lock().unwrap().quitting = true;
            stop_child(&shared); // only a service this program started; one that was already running stays
        }
    });
}

// ---------------------------------------------------------------- Windows details
trait NoWindow {
    fn no_window(&mut self) -> &mut Self;
}
impl NoWindow for Command {
    /// The service is a console program: do not flash a console window for it.
    fn no_window(&mut self) -> &mut Self {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            self.creation_flags(CREATE_NO_WINDOW);
        }
        self
    }
}

/// Text in the system ("ANSI") code page, GBK on a Chinese Windows.
#[cfg(windows)]
fn from_code_page(raw: &[u8]) -> Option<String> {
    use windows_sys::Win32::Globalization::{MultiByteToWideChar, CP_ACP};
    let len = i32::try_from(raw.len()).ok()?;
    let mut wide = vec![0u16; raw.len()]; // a code page never needs more UTF-16 units than it has bytes
    let n = unsafe { MultiByteToWideChar(CP_ACP, 0, raw.as_ptr(), len, wide.as_mut_ptr(), len) };
    (n > 0).then(|| String::from_utf16_lossy(&wide[..n as usize]))
}

#[cfg(not(windows))]
fn from_code_page(_raw: &[u8]) -> Option<String> {
    None
}

/// A job object that ends its processes when this program does, however it ends (a crash included),
/// so the service never keeps port 8765 and the sound card open behind a closed window.
#[cfg(windows)]
mod job {
    use std::os::windows::io::AsRawHandle;
    use std::process::Child;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    pub struct Job(HANDLE);
    // the handle is only ever used behind the state mutex
    unsafe impl Send for Job {}

    impl Job {
        pub fn new() -> Option<Job> {
            unsafe {
                let handle = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if handle.is_null() {
                    return None;
                }
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const core::ffi::c_void,
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                );
                Some(Job(handle))
            }
        }

        pub fn assign(&self, child: &Child) {
            unsafe {
                AssignProcessToJobObject(self.0, child.as_raw_handle() as HANDLE);
            }
        }
    }

    impl Drop for Job {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }
}

#[cfg(not(windows))]
mod job {
    use std::process::Child;

    pub struct Job;
    impl Job {
        pub fn new() -> Option<Job> {
            None
        }
        pub fn assign(&self, _child: &Child) {}
    }
}
