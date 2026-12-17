// A take recorded on an audio track lands where it was played (#5318). The engine runs as the window runs it, on the
// null output and the null input (STUDIO_AUDIO=null): the input "plays" a note on every beat as the output plays the
// beat, captured with a made-up latency on each side (20 ms out, 7 ms in), as a musician playing along to the
// speakers into a microphone would. Every note's onset in the recorded file, placed by the take's start, must fall on
// its beat within a few milliseconds. Then the take as a clip is exported: its notes are on the beats there too.
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::time::{Duration, Instant};

const TEMPO: f64 = 120.0;
/// How far from its beat a note may land
const WITHIN_MS: f64 = 3.0;

struct Engine {
    child: std::process::Child,
    stdin: std::process::ChildStdin,
    rx: mpsc::Receiver<serde_json::Value>,
}

impl Engine {
    fn start(dir: &Path) -> Engine {
        let conf = dir.join("alsa.conf");
        std::fs::write(&conf, "# no devices\n").unwrap();
        let mut child = Command::new(env!("CARGO_BIN_EXE_nightstudio-engine"))
            .arg("serve")
            .env("STUDIO_AUDIO", "null")
            .env("ALSA_CONFIG_PATH", &conf)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let stdin = child.stdin.take().unwrap();
        let out = child.stdout.take().unwrap();
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if let Ok(v) = serde_json::from_str(&line) {
                    let _ = tx.send(v);
                }
            }
        });
        let mut e = Engine { child, stdin, rx };
        e.wait("ready");
        e
    }
    fn send(&mut self, v: serde_json::Value) {
        writeln!(self.stdin, "{v}").unwrap();
    }
    fn wait(&mut self, ev: &str) -> serde_json::Value {
        let until = Instant::now() + Duration::from_secs(10);
        while Instant::now() < until {
            if let Ok(v) = self.rx.recv_timeout(Duration::from_millis(100)) {
                if v["ev"] == ev {
                    return v;
                }
                assert_ne!(v["ev"], "error", "{v}");
            }
        }
        panic!("no {ev} event");
    }
}

impl Drop for Engine {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// A float WAV's first channel and its rate
fn read_wav(path: &Path) -> (Vec<f32>, u32) {
    let b = std::fs::read(path).unwrap();
    let u16_at = |i: usize| u16::from_le_bytes([b[i], b[i + 1]]);
    let u32_at = |i: usize| u32::from_le_bytes([b[i], b[i + 1], b[i + 2], b[i + 3]]);
    let mut i = 12;
    let (mut channels, mut rate, mut bits) = (1, 0, 16);
    loop {
        let size = u32_at(i + 4) as usize;
        match &b[i..i + 4] {
            b"fmt " => {
                channels = u16_at(i + 10) as usize;
                rate = u32_at(i + 12);
                bits = u16_at(i + 22) as usize;
            }
            b"data" => {
                let data = &b[i + 8..(i + 8 + size).min(b.len())];
                let width = bits / 8;
                let s = data
                    .chunks_exact(width * channels)
                    .map(|f| match width {
                        4 => f32::from_le_bytes([f[0], f[1], f[2], f[3]]),
                        _ => i16::from_le_bytes([f[0], f[1]]) as f32 / 32768.0,
                    })
                    .collect();
                return (s, rate);
            }
            _ => {}
        }
        i += 8 + size;
    }
}

/// Where each note starts: the first sample over a threshold after at least 0.1 s of silence, in seconds (a note already
/// sounding at the file's start isn't one)
fn onsets(x: &[f32], rate: u32) -> Vec<f64> {
    let quiet = rate as usize / 10;
    let mut since = 0;
    let mut out = Vec::new();
    for (i, v) in x.iter().enumerate() {
        if v.abs() > 0.01 {
            if since >= quiet {
                out.push(i as f64 / rate as f64);
            }
            since = 0;
        } else {
            since += 1;
        }
    }
    out
}

/// Each onset's distance from the nearest beat in ms, the first sample at `start` beats
fn misses(on: &[f64], start: f64) -> Vec<f64> {
    on.iter()
        .map(|t| {
            let beat = start + t * TEMPO / 60.0;
            (beat - beat.round()).abs() * 60.0 / TEMPO * 1000.0
        })
        .collect()
}

fn song(clips: serde_json::Value) -> serde_json::Value {
    serde_json::json!({
        "version": 1, "name": "Take", "tempo": TEMPO, "bars": 2, "beatsPerBar": 4,
        "tracks": [{"id": 1, "name": "Voice", "kind": "audio", "volume": 1.0, "reverb": 0.0, "delay": 0.0,
                    "clips": clips}]
    })
}

#[test]
fn a_take_lands_where_it_was_played_and_exports_there() {
    let dir: PathBuf = std::env::temp_dir().join(format!("nightstudio-take-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let mut e = Engine::start(&dir);
    e.send(serde_json::json!({"cmd": "project", "dir": dir, "project": song(serde_json::json!([]))}));
    e.send(serde_json::json!({"cmd": "arm", "track": 1, "input": {"node": "", "stereo": false, "channel": 1}}));
    assert_eq!(e.wait("armed")["track"], 1);
    e.send(serde_json::json!({"cmd": "record", "path": dir.join("Audio/Take - Voice.wav")}));
    let path = e.wait("recording")["path"].as_str().unwrap().to_string();
    // From half a beat in, so the take starts between beats
    e.send(serde_json::json!({"cmd": "play", "from": 0.5}));
    std::thread::sleep(Duration::from_millis(3200));
    e.send(serde_json::json!({"cmd": "recordStop"}));
    let rec = e.wait("recorded");
    e.send(serde_json::json!({"cmd": "stop"}));
    let start = rec["start"].as_f64().unwrap();
    let len = rec["len"].as_f64().unwrap();
    assert_eq!(rec["path"], path.as_str());
    assert_eq!(rec["dropped"], 0);
    // It began about where the song did (the input's first sample after play)
    assert!((0.45..0.6).contains(&start), "start {start}");
    let (x, rate) = read_wav(Path::new(&path));
    assert_eq!(rate, 48000);
    assert!((x.len() as f64 / rate as f64 - len).abs() < 1e-6);
    let on = onsets(&x, rate);
    assert!(on.len() >= 5, "{} notes in {len} s", on.len());
    let m = misses(&on, start);
    eprintln!("take: start {start:.4} beats, {} notes, off their beats by {m:.2?} ms", on.len());
    assert!(m.iter().all(|ms| *ms < WITHIN_MS), "{m:?} ms");

    // Exported as a clip at beat 2 from the file's first note on (beat 1 of the take): its notes on the beats there too
    let offset = (1.0 - start) * 60.0 / TEMPO;
    let clip_song =
        song(serde_json::json!([{"file": "Audio/Take - Voice.wav", "start": 2.0, "offset": offset, "len": 1.5}]));
    let song_path = dir.join("Take.studio");
    std::fs::write(&song_path, clip_song.to_string()).unwrap();
    let wav = dir.join("Take.wav");
    let ok = Command::new(env!("CARGO_BIN_EXE_nightstudio-engine"))
        .args(["render", song_path.to_str().unwrap(), wav.to_str().unwrap()])
        .status()
        .unwrap();
    assert!(ok.success());
    let (y, rate) = read_wav(&wav);
    let on = onsets(&y, rate);
    let m = misses(&on, 0.0);
    eprintln!("export: notes at {on:.4?} s, off their beats by {m:.2?} ms");
    assert!(on.len() >= 3 && on[0] >= 0.99 && on[0] < 1.01, "{on:?}");
    assert!(m.iter().all(|ms| *ms < WITHIN_MS), "{m:?} ms");
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn a_take_counted_in_starts_on_the_bar() {
    // Recording's count-in (#5378): the song plays a bar before beat 4 with the input already recording, and nothing
    // captured during the count is kept: the take's first sample is beat 4's, its notes on the beats
    let dir: PathBuf = std::env::temp_dir().join(format!("nightstudio-countin-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let mut e = Engine::start(&dir);
    e.send(serde_json::json!({"cmd": "project", "dir": dir, "project": song(serde_json::json!([]))}));
    e.send(serde_json::json!({"cmd": "arm", "track": 1, "input": {"node": "", "stereo": false, "channel": 1}}));
    assert_eq!(e.wait("armed")["track"], 1);
    e.send(serde_json::json!({"cmd": "record", "path": dir.join("Audio/Count - Voice.wav")}));
    let path = e.wait("recording")["path"].as_str().unwrap().to_string();
    e.send(serde_json::json!({"cmd": "play", "from": 4.0, "countIn": 4.0}));
    // The count lasts 2 s: a second of the take after it
    std::thread::sleep(Duration::from_millis(3200));
    e.send(serde_json::json!({"cmd": "recordStop"}));
    let rec = e.wait("recorded");
    e.send(serde_json::json!({"cmd": "stop"}));
    let start = rec["start"].as_f64().unwrap();
    let len = rec["len"].as_f64().unwrap();
    let ms = (start - 4.0) * 60.0 / TEMPO * 1000.0;
    eprintln!("count-in take: start {start:.5} beats ({ms:.2} ms from beat 4), {len:.3} s");
    assert!(ms.abs() < WITHIN_MS, "start {start}");
    assert!((0.9..1.4).contains(&len), "len {len} s: the count's 2 s were not recorded");
    let (x, rate) = read_wav(Path::new(&path));
    let on = onsets(&x, rate);
    let m = misses(&on, start);
    assert!(!on.is_empty(), "{on:?}");
    assert!(m.iter().all(|ms| *ms < WITHIN_MS), "{m:?} ms");
    let _ = std::fs::remove_dir_all(&dir);
}
