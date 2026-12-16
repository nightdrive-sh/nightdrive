// `nightstudio-engine bench --live`: the engine as the window runs it (`serve`), playing the song in real time into the
// null output (audio.rs: no sound, no sound card), for its whole process's CPU and what it says to the window (#5317).
// It gets an ALSA without devices, as a test window's (#5294): no MIDI keyboard is opened, no Launchkey lit.
use crate::project::Project;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Played before measuring: the song sent and its instruments built
const SETTLE: Duration = Duration::from_secs(1);
const WAIT: Duration = Duration::from_secs(10);

/// What came on stdout while measuring: events by kind, and bytes
#[derive(Default)]
struct Heard {
    events: BTreeMap<String, u64>,
    bytes: u64,
}

/// The process's CPU time so far, in clock ticks (user + system: /proc/PID/stat's 14th and 15th fields)
fn ticks(pid: u32) -> Option<u64> {
    let stat = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
    // The name in parentheses may hold spaces: the fields after its closing one
    let rest = &stat[stat.rfind(')')? + 2..];
    let f: Vec<&str> = rest.split_whitespace().collect();
    Some(f.get(11)?.parse::<u64>().ok()? + f.get(12)?.parse::<u64>().ok()?)
}

fn clock_ticks() -> f64 {
    Command::new("getconf")
        .arg("CLK_TCK")
        .output()
        .ok()
        .and_then(|o| String::from_utf8(o.stdout).ok())
        .and_then(|s| s.trim().parse().ok())
        .unwrap_or(100.0)
}

pub fn live(p: &Project, secs: f64) -> Result<Value, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let dir = std::env::temp_dir().join(format!("nightstudio-bench-{}", std::process::id()));
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let conf = dir.join("alsa.conf");
    std::fs::write(&conf, "# nightstudio-engine bench --live: no MIDI devices and no sound card\n")
        .map_err(|e| e.to_string())?;
    let mut child = Command::new(exe)
        .arg("serve")
        .env("STUDIO_AUDIO", "null")
        .env("ALSA_CONFIG_PATH", &conf)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| e.to_string())?;
    let pid = child.id();
    let out = child.stdout.take().ok_or("no stdout")?;
    let mut stdin = child.stdin.take().ok_or("no stdin")?;
    let heard = Arc::new(Mutex::new(Heard::default()));
    let (tx, rx) = mpsc::channel::<Value>();
    let h = heard.clone();
    std::thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            let Ok(v) = serde_json::from_str::<Value>(&line) else { continue };
            let ev = v["ev"].as_str().unwrap_or("").to_string();
            if let Ok(mut h) = h.lock() {
                *h.events.entry(ev.clone()).or_default() += 1;
                h.bytes += line.len() as u64 + 1;
            }
            if ev == "ready" || ev == "stats" {
                let _ = tx.send(v);
            }
        }
    });
    let mut send = |v: Value| writeln!(stdin, "{v}").map_err(|e| e.to_string());
    let result = (|| {
        let ready = rx.recv_timeout(WAIT).map_err(|_| "the engine didn't start")?;
        if ready["audio"]["ok"] != json!(true) {
            return Err(format!("no null output: {}", ready["audio"]));
        }
        let mut song = p.clone();
        song.loop_start = 0.0;
        song.loop_end = p.song_beats().max(1.0);
        send(json!({"cmd": "project", "project": song}))?;
        send(json!({"cmd": "play", "from": 0}))?;
        std::thread::sleep(SETTLE);
        if let Ok(mut h) = heard.lock() {
            *h = Heard::default();
        }
        // The worst callback counted from here
        send(json!({"cmd": "stats"}))?;
        rx.recv_timeout(WAIT).map_err(|_| "no stats")?;
        let (t0, c0) = (Instant::now(), ticks(pid).ok_or("no CPU time")?);
        std::thread::sleep(Duration::from_secs_f64(secs));
        let (wall, c1) = (t0.elapsed().as_secs_f64(), ticks(pid).ok_or("no CPU time")?);
        send(json!({"cmd": "stats"}))?;
        let stats = rx.recv_timeout(WAIT).map_err(|_| "no stats")?;
        let h = heard.lock().map_err(|_| "poisoned")?;
        let per_sec: BTreeMap<&String, f64> =
            h.events.iter().filter(|(k, _)| k.as_str() != "stats").map(|(k, n)| (k, *n as f64 / wall)).collect();
        Ok(json!({
            "cpuPercent": (c1 - c0) as f64 / clock_ticks() / wall * 100.0,
            "eventsPerSec": per_sec,
            "bytesPerSec": h.bytes as f64 / wall,
            "engine": stats,
        }))
    })();
    let _ = send(json!({"cmd": "quit"}));
    let t = Instant::now();
    while t.elapsed() < Duration::from_secs(2) && matches!(child.try_wait(), Ok(None)) {
        std::thread::sleep(Duration::from_millis(20));
    }
    let _ = child.kill();
    let _ = child.wait();
    let _ = std::fs::remove_dir_all(&dir);
    result
}
