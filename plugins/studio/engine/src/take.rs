// Recording onto an audio track (#5318), the control side's: which track is armed and its input open (capture.rs), and
// the take being recorded, whose writer thread empties the input's ring into a 32-bit float WAV as it fills. The file
// is written where it will stay (no .part to move), its header brought up to date every half second, so a crash keeps
// all but the last moment of a take.
use crate::capture::{self, Input, InputSpec};
use crate::engine;
use crate::wav;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, OnceLock};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

/// How often a take's file is made whole on the disk while it records
const FLUSH_EVERY: Duration = Duration::from_millis(500);
/// A waveform's resolution: a peak every 10 ms
const PEAKS_PER_SEC: usize = 100;

struct Take {
    track: u32,
    path: PathBuf,
    stop: Arc<AtomicBool>,
    writer: JoinHandle<Result<u64, String>>,
    /// Why the file couldn't be written on, once it couldn't
    failed: Arc<OnceLock<String>>,
}

pub struct Recorder {
    shared: Arc<engine::Shared>,
    rate: u32,
    input: Option<(u32, Input)>,
    take: Option<Take>,
}

impl Recorder {
    pub fn new(shared: Arc<engine::Shared>, rate: u32) -> Self {
        Recorder { shared, rate, input: None, take: None }
    }

    pub fn armed(&self) -> Option<u32> {
        self.input.as_ref().map(|(t, _)| *t)
    }

    /// Track `track` armed with its input (None disarms): the input opened, and the one before closed, a take on it
    /// ended first (its `recorded` event returned)
    pub fn arm(&mut self, track: Option<u32>, spec: Option<InputSpec>) -> (Result<(), String>, Option<Value>) {
        if let (Some(t), Some(s), Some((at, input))) = (track, spec.as_ref(), self.input.as_ref()) {
            if *at == t && input.spec == *s {
                return (Ok(()), None);
            }
        }
        let ended = self.stop();
        self.input = None;
        let (Some(track), Some(spec)) = (track, spec) else { return (Ok(()), ended) };
        match capture::open(spec, self.rate, self.shared.clone()) {
            Ok(input) => {
                self.input = Some((track, input));
                (Ok(()), ended)
            }
            Err(e) => (Err(e), ended),
        }
    }

    /// A take begins on the armed track, into a new file at `path` (" 2", " 3"… before .wav if there is one already):
    /// its samples go from the first one captured while the song plays. The file's path.
    pub fn record(&mut self, path: &str) -> Result<String, String> {
        if self.take.is_some() {
            return Err("A take is recording already".into());
        }
        let Some((track, input)) = self.input.as_ref() else { return Err("No track is armed to record".into()) };
        let path = free_path(Path::new(path));
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
        }
        let s = input.shared.clone();
        let mut w = wav::Writer::create(&path, s.channels, s.rate).map_err(|e| format!("{}: {e}", path.display()))?;
        // Anything a slow input pushed after the take before had ended isn't this one's (review)
        let mut scrap = [0f32; 4096];
        while s.ring.pop(&mut scrap) > 0 {}
        s.frames.store(0, Ordering::Relaxed);
        s.dropped.store(0, Ordering::Relaxed);
        s.start.store(f64::NAN.to_bits(), Ordering::Relaxed);
        s.take.fetch_add(1, Ordering::AcqRel);
        s.recording.store(true, Ordering::Release);
        let stop = Arc::new(AtomicBool::new(false));
        let st = stop.clone();
        let failed: Arc<OnceLock<String>> = Arc::default();
        let f = failed.clone();
        let writer = std::thread::spawn(move || {
            let mut buf = vec![0f32; 16384];
            let mut flushed = Instant::now();
            let mut stopping: Option<Instant> = None;
            // A write that fails (a full disk) ends the file there, said at once (tick); the ring is still emptied, so
            // the take ends as usual and what was written becomes its clip
            let mut good = Some(());
            loop {
                let n = s.ring.pop(&mut buf);
                let mut wrote = || -> std::io::Result<()> {
                    if n > 0 {
                        w.write(&buf[..n])?;
                    }
                    if flushed.elapsed() > FLUSH_EVERY {
                        w.flush()?;
                        flushed = Instant::now();
                    }
                    Ok(())
                };
                if good.is_some() {
                    if let Err(e) = wrote() {
                        let _ = f.set(e.to_string());
                        good = None;
                    }
                }
                if stopping.is_none() && st.load(Ordering::Acquire) {
                    stopping = Some(Instant::now());
                }
                // Stopped: a block the input was pushing as it stopped has had time to land, and the ring is empty
                if stopping.is_some_and(|t| t.elapsed() > Duration::from_millis(30)) && s.ring.waiting() == 0 {
                    break;
                }
                if n == 0 {
                    std::thread::sleep(Duration::from_millis(5));
                }
            }
            let frames = w.frames();
            // The header made whole for what got there; a disk still full keeps the one written last
            let _ = w.finish();
            Ok(frames)
        });
        let shown = path.to_string_lossy().into_owned();
        self.take = Some(Take { track: *track, path, stop, writer, failed });
        Ok(shown)
    }

    /// The take ended, its file whole: its `recorded` event ({track, path, start, len, channels, rate, dropped}, len 0
    /// and the file gone when nothing was recorded: the song never played), or None with no take
    pub fn stop(&mut self) -> Option<Value> {
        let take = self.take.take()?;
        let s = self.input.as_ref().map(|(_, i)| i.shared.clone())?;
        s.recording.store(false, Ordering::Release);
        take.stop.store(true, Ordering::Release);
        let written = take.writer.join().unwrap_or_else(|_| Err("the writer stopped".into()));
        let path = take.path.to_string_lossy().into_owned();
        let frames = match written {
            Ok(f) => f,
            Err(e) => return Some(json!({"ev": "error", "message": format!("Couldn't write {path}: {e}")})),
        };
        let start = f64::from_bits(s.start.load(Ordering::Acquire));
        if frames == 0 || !start.is_finite() {
            let _ = std::fs::remove_file(&take.path);
            return Some(json!({"ev": "recorded", "track": take.track, "path": path, "len": 0}));
        }
        Some(json!({
            "ev": "recorded", "track": take.track, "path": path,
            "start": start, "len": frames as f64 / s.rate as f64,
            "channels": s.channels, "rate": s.rate, "dropped": s.dropped.load(Ordering::Relaxed),
            "error": take.failed.get(),
        }))
    }

    /// While armed: the input's level since the last (the meter), and how long the take is so far
    pub fn tick(&self) -> Option<Value> {
        let (track, input) = self.input.as_ref()?;
        let s = &input.shared;
        let peak = f32::from_bits(s.peak.swap(0, Ordering::Relaxed));
        let secs = self.take.as_ref().map(|_| s.frames.load(Ordering::Relaxed) as f64 / s.rate as f64);
        // Where the take began, once known: the window keeps it, for a take whose engine ends before `recorded`
        let start = f64::from_bits(s.start.load(Ordering::Acquire));
        let path = self.take.as_ref().map(|t| t.path.to_string_lossy().into_owned());
        let error = self.take.as_ref().and_then(|t| t.failed.get().cloned());
        Some(json!({
            "ev": "input", "track": track, "peak": (peak as f64 * 1000.0).round() / 1000.0,
            "secs": secs, "start": start.is_finite().then_some(start), "path": path, "error": error,
        }))
    }

    /// The protocol's recording commands (docs/protocol.md), the events they answer with now; `later` sends one that
    /// comes from another thread (a waveform read). None: not one of these commands.
    pub fn handle(
        &mut self,
        cmd: &str,
        v: &Value,
        control: &mut crate::control::Control,
        later: impl Fn(Value) + Send + 'static,
    ) -> Option<Vec<Value>> {
        let mut out = Vec::new();
        let path = v.get("path").and_then(Value::as_str).unwrap_or("").to_string();
        match cmd {
            "inputs" => {
                let mut ev = capture::sources();
                ev["ev"] = json!("inputs");
                out.push(ev);
            }
            "arm" => {
                let track = v.get("track").and_then(Value::as_u64).map(|n| n as u32);
                let spec = v.get("input").map(InputSpec::from_json).or(track.map(|_| InputSpec::from_json(&json!({}))));
                let (result, ended) = self.arm(track, spec);
                out.extend(ended);
                match result {
                    Ok(()) => out.push(json!({"ev": "armed", "track": self.armed()})),
                    Err(e) => out.push(json!({"ev": "armed", "track": null, "error": e})),
                }
            }
            "record" => {
                out.extend(self.stop());
                match self.record(&path) {
                    Ok(p) => out.push(json!({"ev": "recording", "track": self.armed(), "path": p})),
                    Err(e) => out.push(json!({"ev": "error", "message": e})),
                }
            }
            "recordStop" => {
                if let Some(ev) = self.stop() {
                    // Its file is read anew when a clip of it is played
                    if let Some(p) = ev.get("path").and_then(Value::as_str) {
                        control.clips.forget(Path::new(p));
                    }
                    out.push(ev);
                }
            }
            "peaks" => {
                let full = control.clips.path(&path);
                std::thread::spawn(move || {
                    later(match peaks(&full) {
                        Ok(mut ev) => {
                            ev["ev"] = json!("peaks");
                            ev["path"] = json!(path);
                            ev
                        }
                        Err(e) => json!({"ev": "peaks", "path": path, "error": e}),
                    })
                });
            }
            _ => return None,
        }
        Some(out)
    }
}

/// path, or the same with " 2", " 3"… before its extension: a take never writes over another
fn free_path(path: &Path) -> PathBuf {
    if !path.exists() {
        return path.to_path_buf();
    }
    let stem = path.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let ext = path.extension().map(|s| s.to_string_lossy().into_owned()).unwrap_or_else(|| "wav".into());
    (2..)
        .map(|n| path.with_file_name(format!("{stem} {n}.{ext}")))
        .find(|p| !p.exists())
        .unwrap_or_else(|| path.to_path_buf())
}

/// A WAV's waveform for the window: its loudest sample every 10 ms (both sides), its length and rate
pub fn peaks(path: &Path) -> Result<Value, String> {
    let a = wav::read(path)?;
    let every = (a.rate as usize / PEAKS_PER_SEC).max(1);
    let right = a.right.as_deref().unwrap_or(&a.left);
    let peaks: Vec<f64> = a
        .left
        .chunks(every)
        .zip(right.chunks(every))
        .map(|(l, r)| {
            let p = l.iter().chain(r.iter()).fold(0f32, |m, v| m.max(v.abs()));
            // Rounded up, never down, and a float take's sample past full level kept: Normalize reads the clip's peak
            // from these (#5319) and must not take it for quieter than it is
            (p as f64 * 1000.0).ceil() / 1000.0
        })
        .collect();
    Ok(json!({"secs": a.secs(), "rate": a.rate, "every": every as f64 / a.rate as f64, "peaks": peaks}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_take_never_writes_over_another() {
        let dir = std::env::temp_dir().join(format!("nightstudio-take-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("Song - Vocal.wav");
        assert_eq!(free_path(&p), p);
        std::fs::write(&p, b"x").unwrap();
        std::fs::write(dir.join("Song - Vocal 2.wav"), b"x").unwrap();
        assert_eq!(free_path(&p), dir.join("Song - Vocal 3.wav"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn a_waveforms_peaks_are_never_quieter_than_the_take() {
        // Normalize reads a clip's peak from them (#5319): 0.0665 must not come out as 0.066, nor 1.5 as 1
        let dir = std::env::temp_dir().join(format!("nightstudio-peaks-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("peaks.wav");
        let mut w = wav::Writer::create(&p, 1, 48000).unwrap();
        let mut x = vec![0f32; 960];
        x[100] = -0.0665;
        x[700] = 1.5;
        w.write(&x).unwrap();
        w.finish().unwrap();
        let v = peaks(&p).unwrap();
        let _ = std::fs::remove_dir_all(&dir);
        let got: Vec<f64> = v["peaks"].as_array().unwrap().iter().map(|p| p.as_f64().unwrap()).collect();
        assert_eq!(got, vec![0.067, 1.5]);
    }
}
