// An audio track's input (#5318): a PipeWire source (a microphone, a guitar's interface, one of its channels or two),
// captured on a thread of its own through ALSA's PipeWire plugin, which picks the source by its node name. While a
// track is armed it only measures the level; while a take records, each block also goes into the ring (ring.rs), which
// the take's writer empties onto the disk (take.rs), and the take's start is found from when its samples were captured
// (clock.rs). STUDIO_AUDIO=null captures a test signal instead: a plucked note on every beat as the null output plays
// it, so a test can check that a take lands on the beats.
use crate::clock::{self, Clock};
use crate::ring::Ring;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::Arc;
use std::thread::JoinHandle;
use std::time::Duration;

/// Frames a block: ~5 ms at 48 kHz, as the output's period
const PERIOD: usize = 256;
/// The ring holds this long of the input: a disk that stalls for less loses nothing
const RING_SECS: usize = 20;
/// The null input's made-up latency (capture to the engine), on top of the null output's (audio.rs)
pub const NULL_LATENCY_NS: u64 = 7_000_000;
/// A take's start is the mean of its first blocks' (each block's capture moment less what came before it), so one
/// block's late wake-up doesn't move the whole take
const START_BLOCKS: u32 = 64;

/// Which input an audio track records: a source by its PipeWire node name ("" the system's default), and mono (one of
/// its channels, from 1) or stereo (its first two)
#[derive(Clone, Debug, PartialEq)]
pub struct InputSpec {
    pub node: String,
    pub stereo: bool,
    pub channel: u16,
}

impl InputSpec {
    pub fn from_json(v: &Value) -> Self {
        InputSpec {
            node: v.get("node").and_then(Value::as_str).unwrap_or("").to_string(),
            stereo: v.get("stereo").and_then(Value::as_bool).unwrap_or(false),
            channel: v.get("channel").and_then(Value::as_u64).unwrap_or(1).clamp(1, 64) as u16,
        }
    }
    /// Channels in the file
    pub fn channels(&self) -> u16 {
        if self.stereo {
            2
        } else {
            1
        }
    }
}

/// What the input's thread and the rest share
pub struct Shared {
    pub rate: u32,
    pub channels: u16,
    /// The loudest sample since the control side last took it
    pub peak: AtomicU32,
    pub ring: Ring,
    /// A take wants samples; its number changes with each take
    pub recording: AtomicBool,
    pub take: AtomicU64,
    /// The take's start in beats (f64 bits; NaN until its first sample), frames pushed, frames lost to a full ring
    pub start: AtomicU64,
    pub frames: AtomicU64,
    pub dropped: AtomicU64,
    stop: AtomicBool,
}

pub struct Input {
    pub spec: InputSpec,
    pub shared: Arc<Shared>,
    thread: Option<JoinHandle<()>>,
}

impl Drop for Input {
    fn drop(&mut self) {
        self.shared.stop.store(true, Ordering::Relaxed);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

/// The sources there are, by `pactl` (PipeWire's Pulse side): [{node, name, channels, monitor}], the default first
pub fn sources() -> Value {
    let out = std::process::Command::new("pactl").args(["-f", "json", "list", "sources"]).output();
    let list: Vec<Value> = out
        .ok()
        .filter(|o| o.status.success())
        .and_then(|o| serde_json::from_slice::<Value>(&o.stdout).ok())
        .and_then(|v| v.as_array().cloned())
        .unwrap_or_default();
    let default = std::process::Command::new("pactl")
        .arg("get-default-source")
        .output()
        .ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default();
    let inputs: Vec<Value> = list
        .iter()
        .map(|s| {
            let node = s.get("name").and_then(Value::as_str).unwrap_or("");
            let class = s.pointer("/properties/device.class").and_then(Value::as_str).unwrap_or("");
            json!({
                "node": node,
                "name": s.get("description").and_then(Value::as_str).unwrap_or(node),
                "channels": channels_of(s),
                "monitor": class == "monitor" || node.ends_with(".monitor"),
            })
        })
        .collect();
    json!({"inputs": inputs, "default": default})
}

/// The channels of a source by its node name ("" the default), as pactl says
fn source_channels(node: &str) -> Option<u64> {
    let all = sources();
    let node = if node.is_empty() { all["default"].as_str()? } else { node };
    all["inputs"].as_array()?.iter().find(|s| s["node"] == node)?["channels"].as_u64()
}

/// A source's channels, from its channel map ("front-left,front-right") or its sample spec ("s32le 2ch 48000Hz")
fn channels_of(s: &Value) -> u64 {
    if let Some(map) = s.get("channel_map").and_then(Value::as_str).filter(|m| !m.is_empty()) {
        return map.split(',').count() as u64;
    }
    s.get("sample_specification")
        .and_then(Value::as_str)
        .and_then(|spec| spec.split_whitespace().find_map(|w| w.strip_suffix("ch")?.parse().ok()))
        .unwrap_or(2)
}

/// Opens the input and starts its thread: the null input's test signal under STUDIO_AUDIO=null, else the source through
/// ALSA at the output's rate (PipeWire converts a source of another rate, once)
pub fn open(spec: InputSpec, rate: u32, clock: Arc<crate::engine::Shared>) -> Result<Input, String> {
    let channels = spec.channels();
    let shared = Arc::new(Shared {
        rate,
        channels,
        peak: AtomicU32::new(0),
        ring: Ring::new(RING_SECS * rate as usize * channels as usize),
        recording: AtomicBool::new(false),
        take: AtomicU64::new(0),
        start: AtomicU64::new(f64::NAN.to_bits()),
        frames: AtomicU64::new(0),
        dropped: AtomicU64::new(0),
        stop: AtomicBool::new(false),
    });
    let s = shared.clone();
    // STUDIO_INPUT=alsa: the real input under the null output, for trying a source without a sound card's output
    let real = std::env::var("STUDIO_INPUT").is_ok_and(|v| v == "alsa");
    let thread = if crate::audio::null_wanted() && !real {
        std::thread::spawn(move || null_input(&s, &clock.clock))
    } else {
        let (ready_tx, ready_rx) = std::sync::mpsc::channel();
        let spec2 = spec.clone();
        let t = std::thread::spawn(move || alsa_input(&spec2, &s, &clock.clock, ready_tx));
        match ready_rx.recv_timeout(Duration::from_secs(5)) {
            Ok(Ok(())) => {
                // The input's PipeWire context may have raised RLIMIT_RTTIME's soft limit to the hard (rt.rs)
                crate::rt::recap();
                t
            }
            Ok(Err(e)) => {
                let _ = t.join();
                return Err(e);
            }
            Err(_) => {
                // Given up on: should it open late, it stops at once rather than capture for no one (review)
                shared.stop.store(true, Ordering::Relaxed);
                return Err("The input didn't open".into());
            }
        }
    };
    Ok(Input { spec, shared, thread: Some(thread) })
}

/// A take in progress, the input thread's side: which take, where its samples go, how its start is being found
#[derive(Default)]
struct Feed {
    take: u64,
    started: bool,
    /// The capture moment of the take's first frame, in ns, and the sum and count of its start's estimates
    first_ns: f64,
    sum: f64,
    count: u32,
}

impl Shared {
    /// One block of frames (the file's channels, interleaved) captured from `cap_ns` on: measured, and into the take
    /// if one records. `gap`: the input lost samples just before (an overrun): the take is kept in time with silence.
    fn block(&self, frames: &[f32], cap_ns: u64, gap: bool, feed: &mut Feed, clock: &Clock) {
        let peak = frames.iter().fold(0f32, |m, v| m.max(v.abs()));
        if peak > f32::from_bits(self.peak.load(Ordering::Relaxed)) {
            self.peak.store(peak.to_bits(), Ordering::Relaxed);
        }
        if !self.recording.load(Ordering::Acquire) {
            return;
        }
        let take = self.take.load(Ordering::Acquire);
        if feed.take != take {
            *feed = Feed { take, ..Feed::default() };
        }
        let ch = self.channels as usize;
        let ns_per_frame = 1e9 / self.rate as f64;
        let Some(c) = clock.read() else { return };
        let mut from = 0;
        if !feed.started {
            // The take begins once the song plays, at the first sample at or after the song's start
            if !c.playing() {
                return;
            }
            // Not what was captured before the song began to be heard, nor before its start
            let b = c.beat_at(cap_ns);
            let before_song = if b < 0.0 { -b / c.bps * self.rate as f64 } else { 0.0 };
            let before_heard = (c.from_ns as f64 - cap_ns as f64) / ns_per_frame;
            from = (before_song.max(before_heard).max(0.0).ceil() as usize).min(frames.len() / ch);
            if from * ch >= frames.len() {
                return;
            }
            feed.started = true;
            feed.first_ns = cap_ns as f64 + from as f64 * ns_per_frame;
        } else if gap {
            // Silence for what was lost, so what follows stays where it was played
            let expected = feed.first_ns + self.frames.load(Ordering::Relaxed) as f64 * ns_per_frame;
            let lost = ((cap_ns as f64 - expected) / ns_per_frame).round();
            if lost > 0.0 {
                let zeros = [0f32; PERIOD * 2];
                let mut left = lost as usize * ch;
                while left > 0 {
                    let n = left.min(zeros.len() - zeros.len() % ch);
                    self.push(&zeros[..n], ch);
                    left -= n;
                }
            }
        }
        let before = self.frames.load(Ordering::Relaxed);
        // This block's word on where the take started: where its first frame was played, less the frames before it
        if feed.count < START_BLOCKS && c.playing() {
            let at = cap_ns as f64 + from as f64 * ns_per_frame;
            let estimate = c.beat_at(at as u64) - before as f64 / self.rate as f64 * c.bps;
            // A loop that came round meanwhile makes the clock's beat jump: such a block says nothing
            let mean = if feed.count == 0 { estimate } else { feed.sum / feed.count as f64 };
            if (estimate - mean).abs() < 0.05 * c.bps.max(0.1) {
                feed.sum += estimate;
                feed.count += 1;
                self.start.store((feed.sum / feed.count as f64).to_bits(), Ordering::Release);
            }
        }
        self.push(&frames[from * ch..], ch);
    }

    fn push(&self, samples: &[f32], ch: usize) {
        let n = self.ring.push(samples, ch);
        self.frames.fetch_add((n / ch) as u64, Ordering::Relaxed);
        if n < samples.len() {
            self.dropped.fetch_add(((samples.len() - n) / ch) as u64, Ordering::Relaxed);
        }
    }
}

/// The source by ALSA's PipeWire plugin ("pipewire:NODE=…"), else ALSA's default for a system without it
fn alsa_input(spec: &InputSpec, s: &Shared, clock: &Clock, ready: std::sync::mpsc::Sender<Result<(), String>>) {
    use alsa::pcm::{Access, Format, HwParams, PCM};
    use alsa::{Direction, ValueOr};
    // All the source's channels, its own one picked here: opened with fewer, PipeWire would mix them down (a guitar in an
    // interface's first input and a quiet second would come at half its level, with the other's noise)
    let need = if spec.stereo { 2 } else { spec.channel.max(1) as u32 };
    let src_channels = source_channels(&spec.node).map_or(need, |n| (n as u32).max(need));
    let names: Vec<String> = if spec.node.is_empty() {
        vec!["pipewire".into(), "default".into()]
    } else {
        vec![format!("pipewire:NODE={}", spec.node)]
    };
    let open = |name: &str| -> Result<PCM, String> {
        let pcm = PCM::new(name, Direction::Capture, false).map_err(|e| format!("{name}: {e}"))?;
        {
            let hw = HwParams::any(&pcm).map_err(|e| e.to_string())?;
            hw.set_access(Access::RWInterleaved).map_err(|e| e.to_string())?;
            hw.set_format(Format::FloatLE).map_err(|e| e.to_string())?;
            hw.set_channels(src_channels).map_err(|e| format!("{src_channels} channels: {e}"))?;
            hw.set_rate(s.rate, ValueOr::Nearest).map_err(|e| e.to_string())?;
            hw.set_period_size_near(PERIOD as alsa::pcm::Frames, ValueOr::Nearest).map_err(|e| e.to_string())?;
            hw.set_buffer_size_near((PERIOD * 8) as alsa::pcm::Frames).map_err(|e| e.to_string())?;
            pcm.hw_params(&hw).map_err(|e| e.to_string())?;
        }
        let rate = pcm.hw_params_current().and_then(|h| h.get_rate()).map_err(|e| e.to_string())?;
        if rate != s.rate {
            // Never a second conversion of the take: the file is at the rate the song plays
            return Err(format!("the input runs at {rate} Hz, not the song's {} Hz", s.rate));
        }
        pcm.start().map_err(|e| e.to_string())?;
        Ok(pcm)
    };
    let mut failed = String::new();
    let mut pcm = None;
    for n in &names {
        match open(n) {
            Ok(p) => {
                pcm = Some(p);
                break;
            }
            Err(e) => failed = e,
        }
    }
    let Some(pcm) = pcm else {
        let _ = ready.send(Err(format!("Couldn't open the input: {failed}")));
        return;
    };
    let io = match pcm.io_f32() {
        Ok(io) => io,
        Err(e) => {
            let _ = ready.send(Err(e.to_string()));
            return;
        }
    };
    let _ = ready.send(Ok(()));
    let ch_in = src_channels as usize;
    let ch = s.channels as usize;
    let mut buf = vec![0f32; PERIOD * ch_in];
    let mut out = vec![0f32; PERIOD * ch];
    let mut feed = Feed::default();
    let mut gap = false;
    let ns_per_frame = 1e9 / s.rate as f64;
    while !s.stop.load(Ordering::Relaxed) {
        let n = match io.readi(&mut buf) {
            Ok(n) => n,
            Err(e) => {
                // An overrun: the input goes on, and the next block's gap is filled with silence
                gap = true;
                if pcm.try_recover(e, true).is_err() {
                    std::thread::sleep(Duration::from_millis(5));
                }
                continue;
            }
        };
        let now = clock::now_ns();
        // What is still waiting to be read, and the hardware's delay, came after this block's last frame
        let delay = pcm.delay().unwrap_or(0).max(0) as f64;
        let cap_ns = (now as f64 - (delay + n as f64) * ns_per_frame).max(0.0) as u64;
        pick(&buf[..n * ch_in], ch_in, spec, &mut out[..n * ch]);
        s.block(&out[..n * ch], cap_ns, gap, &mut feed, clock);
        gap = false;
    }
}

/// The file's channels out of the source's: its channel (mono) or its first two (stereo)
fn pick(input: &[f32], ch_in: usize, spec: &InputSpec, out: &mut [f32]) {
    let frames = input.len() / ch_in.max(1);
    for f in 0..frames {
        let i = &input[f * ch_in..(f + 1) * ch_in];
        if spec.stereo {
            out[2 * f] = i[0];
            out[2 * f + 1] = if ch_in > 1 { i[1] } else { i[0] };
        } else {
            out[f] = i[(spec.channel as usize - 1).min(ch_in - 1)];
        }
    }
}

/// The null input: a plucked note on every beat the null output plays, as a musician playing along would make it,
/// captured NULL_LATENCY_NS before the engine gets it
fn null_input(s: &Shared, clock: &Clock) {
    let ch = s.channels as usize;
    let period = Duration::from_secs_f64(PERIOD as f64 / s.rate as f64);
    let ns_per_frame = 1e9 / s.rate as f64;
    let mut out = vec![0f32; PERIOD * ch];
    let mut feed = Feed::default();
    let mut next = std::time::Instant::now();
    while !s.stop.load(Ordering::Relaxed) {
        let cap_ns = clock::now_ns().saturating_sub(NULL_LATENCY_NS + (PERIOD as f64 * ns_per_frame) as u64);
        let c = clock.read();
        for f in 0..PERIOD {
            let v = c.filter(|c| c.playing()).map_or(0.0, |c| {
                let b = c.beat_at(cap_ns + (f as f64 * ns_per_frame) as u64);
                test_note((b - b.floor()) / c.bps, b.floor() as i64)
            });
            for k in 0..ch {
                out[f * ch + k] = v;
            }
        }
        s.block(&out, cap_ns, false, &mut feed, clock);
        next += period;
        let now = std::time::Instant::now();
        if next > now {
            std::thread::sleep(next - now);
        } else {
            next = now;
        }
    }
}

/// The null input's note, `secs` after a beat: a plucked tone that dies out well before the next beat (silent from 0.3 s)
pub fn test_note(secs: f64, beat: i64) -> f32 {
    if !(0.0..0.3).contains(&secs) {
        return 0.0;
    }
    // Every bar's first beat a fifth higher, so the waveform shows the bars
    let f = if beat.rem_euclid(4) == 0 { 330.0 } else { 220.0 };
    let w = std::f64::consts::TAU * f * secs;
    ((w.sin() * 0.7 + (2.0 * w).sin() * 0.2) * (-secs * 9.0).exp() * 0.8) as f32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_sources_channels_come_from_its_map_or_its_spec() {
        assert_eq!(channels_of(&json!({"channel_map": "mono"})), 1);
        assert_eq!(channels_of(&json!({"channel_map": "front-left,front-right"})), 2);
        assert_eq!(channels_of(&json!({"sample_specification": "s32le 4ch 48000Hz"})), 4);
    }

    #[test]
    fn mono_takes_its_channel_and_stereo_the_first_two() {
        let input = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0];
        let mut out = [0f32; 2];
        pick(&input, 3, &InputSpec { node: String::new(), stereo: false, channel: 2 }, &mut out);
        assert_eq!(out, [2.0, 5.0]);
        let mut out = [0f32; 4];
        pick(&input, 3, &InputSpec { node: String::new(), stereo: true, channel: 1 }, &mut out);
        assert_eq!(out, [1.0, 2.0, 4.0, 5.0]);
    }
}
