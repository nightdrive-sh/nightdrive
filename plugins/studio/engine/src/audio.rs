// The sound card: the default output (PipeWire, through its ALSA plugin), with a small buffer so a key pressed or a
// note drawn sounds at once. The engine renders straight into its callback, which times itself (Health) for the
// watchdog and `stats` (#5317). STUDIO_AUDIO=null plays into nothing instead, on a clock of its own: a test window or a
// measurement without a sound card still plays (the playhead moves, the meters show).
use crate::engine::Engine;
use crate::health::Health;
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{BufferSize, Device, SampleFormat, SampleRate, SizedSample, Stream, StreamConfig};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Frames per callback asked for: ~5 ms at 48 kHz. PipeWire runs the whole graph the output is in at the shortest
/// period any of its streams asks for, the system's own sound chain too (Easy Effects, a MacBook's speaker DSP and
/// speakersafetyd): asked for 64 frames at 44.1 kHz (1.5 ms, below), that chain ran at the edge of the CPU, and a volume
/// key (its tick a stream of its own, a few processes) made it crackle or cut out (#5315).
const PERIOD_FRAMES: u32 = 256;
/// cpal's ALSA host splits a fixed buffer into four periods (period = buffer / 4)
const PERIODS: u32 = 4;
/// The rate asked for when the device has it: PipeWire's own (clock.rate). cpal's default picks 44.1 kHz whenever a
/// device allows it, and a stream at another rate than the graph's switches the speakers' rate as it starts (the
/// MacBook's speaker chain is set up again) or is resampled.
const RATE: u32 = 48000;
const MAX_FRAMES: usize = 8192;
/// The null output's made-up latency: its samples are "heard" this long after they are rendered, as a sound card's
/// are, so a take recorded from the null input (capture.rs) has a latency to make up for, as a real one has (#5318)
pub const NULL_LATENCY_NS: u64 = 20_000_000;

/// What keeps the sound going while held: a sound card's stream, or the null output's clock
enum Keep {
    Stream(#[allow(dead_code)] Stream),
    Null(Arc<AtomicBool>),
}

impl Drop for Keep {
    fn drop(&mut self) {
        if let Keep::Null(stop) = self {
            stop.store(true, Ordering::Relaxed);
        }
    }
}

pub struct Output {
    _keep: Keep,
    pub sample_rate: u32,
    pub device: String,
    pub health: Arc<Health>,
}

/// STUDIO_AUDIO=null: no sound card, the engine played into nothing on a clock of its own
pub fn null_wanted() -> bool {
    std::env::var("STUDIO_AUDIO").is_ok_and(|v| v == "null")
}

/// The engine is made once a stream has opened and its rate is known: `make` gets it and returns the engine the
/// stream will own
pub fn open(make: impl FnOnce(f32) -> Engine) -> Result<Output, String> {
    if null_wanted() {
        return Ok(open_null(make(RATE as f32)));
    }
    let health = Arc::new(Health::default());
    let host = cpal::default_host();
    let device = host.default_output_device().ok_or("No sound output found")?;
    let name = device.name().unwrap_or_else(|_| "Output".into());
    let supported = device.default_output_config().map_err(|e| e.to_string())?;
    let format = supported.sample_format();
    let config: StreamConfig = supported.into();
    // The same format and channels at RATE, if the device has it
    let ranges: Vec<(u32, u32)> = device
        .supported_output_configs()
        .map(|it| {
            it.filter(|c| c.sample_format() == format && c.channels() == config.channels)
                .map(|c| (c.min_sample_rate().0, c.max_sample_rate().0))
                .collect()
        })
        .unwrap_or_default();
    // RATE first, then the device's own should it refuse RATE after all; each with a small buffer first, then the
    // device's default buffer for one that refuses it
    let own = config.sample_rate.0;
    let mut tries = Vec::new();
    for rate in [pick_rate(&ranges, own), own] {
        for buffer in [BufferSize::Fixed(PERIOD_FRAMES * PERIODS), BufferSize::Default] {
            let c = StreamConfig { sample_rate: SampleRate(rate), buffer_size: buffer, ..config.clone() };
            if !tries.contains(&c) {
                tries.push(c);
            }
        }
    }
    // The engine is made only once a stream has opened, at its rate; until then (between build and here) the
    // callback plays silence. Only the audio thread locks it after that.
    let slot: Arc<Mutex<Option<Engine>>> = Arc::new(Mutex::new(None));
    let mut failed = String::from("No way to open the sound output");
    for c in &tries {
        match build(&device, c, format, slot.clone(), health.clone()) {
            Ok(stream) => {
                let sample_rate = c.sample_rate.0;
                if let Ok(mut s) = slot.lock() {
                    *s = Some(make(sample_rate as f32));
                }
                stream.play().map_err(|e| e.to_string())?;
                crate::rt::start(health.rt.clone(), false);
                return Ok(Output { _keep: Keep::Stream(stream), sample_rate, device: name, health });
            }
            Err(e) => failed = e,
        }
    }
    Err(failed)
}

/// Whether the default output opens now: a stream built and dropped at once, playing nothing. For an engine that
/// started without one, to start again once there is (serve.rs).
pub fn available() -> bool {
    let Some(device) = cpal::default_host().default_output_device() else { return false };
    let Ok(supported) = device.default_output_config() else { return false };
    let format = supported.sample_format();
    let config: StreamConfig = supported.into();
    match format {
        SampleFormat::F32 => quiet::<f32>(&device, &config),
        SampleFormat::I16 => quiet::<i16>(&device, &config),
        SampleFormat::I32 => quiet::<i32>(&device, &config),
        _ => false,
    }
}

fn quiet<T: SizedSample + Send + 'static>(device: &Device, config: &StreamConfig) -> bool {
    let silence = |data: &mut [T], _: &cpal::OutputCallbackInfo| data.fill(T::EQUILIBRIUM);
    // Played too, as open() does: one that builds but won't play would start the engine again and again
    device.build_output_stream(config, silence, |_| {}, None).is_ok_and(|s| s.play().is_ok())
}

/// The null output (STUDIO_AUDIO=null): the engine rendered a period at a time on the clock, as a sound card would
/// ask for it, its samples thrown away
fn open_null(mut engine: Engine) -> Output {
    let health = Arc::new(Health::default());
    let stop = Arc::new(AtomicBool::new(false));
    let (h, s) = (health.clone(), stop.clone());
    // For the watchdog's test (tests/watchdog.rs): the callbacks stop after this many seconds, as a sound card's do when
    // it goes away
    let stall: Option<Duration> =
        std::env::var("STUDIO_AUDIO_STALL").ok().and_then(|v| v.parse().ok()).map(Duration::from_secs_f64);
    let began = Instant::now();
    crate::rt::start(health.rt.clone(), true);
    std::thread::spawn(move || {
        let frames = PERIOD_FRAMES as usize;
        let period = Duration::from_secs_f64(frames as f64 / RATE as f64);
        let (mut l, mut r) = (vec![0f32; frames], vec![0f32; frames]);
        let mut next = Instant::now();
        while !s.load(Ordering::Relaxed) && stall.is_none_or(|d| began.elapsed() < d) {
            let heard = crate::clock::now_ns() + NULL_LATENCY_NS;
            h.timed(frames, RATE as f32, || engine.render_at(&mut l, &mut r, Some(heard)));
            next += period;
            let now = Instant::now();
            if next > now {
                std::thread::sleep(next - now);
            } else if now - next > period * PERIODS {
                // Fallen behind by more than a sound card's buffer (a machine suspended, say): from now on
                next = now;
            }
        }
    });
    Output { _keep: Keep::Null(stop), sample_rate: RATE, device: "None (STUDIO_AUDIO=null)".into(), health }
}

fn build(
    device: &Device,
    cfg: &StreamConfig,
    format: SampleFormat,
    engine: Arc<Mutex<Option<Engine>>>,
    health: Arc<Health>,
) -> Result<Stream, String> {
    match format {
        SampleFormat::F32 => stream::<f32>(device, cfg, engine, health, |x| x),
        SampleFormat::I16 => stream::<i16>(device, cfg, engine, health, |x| (x.clamp(-1.0, 1.0) * 32767.0) as i16),
        SampleFormat::I32 => {
            stream::<i32>(device, cfg, engine, health, |x| (x.clamp(-1.0, 1.0) as f64 * 2147483647.0) as i32)
        }
        other => Err(format!("Unsupported sample format {other}")),
    }
}

fn stream<T: SizedSample + Send + 'static>(
    device: &Device,
    cfg: &StreamConfig,
    engine: Arc<Mutex<Option<Engine>>>,
    health: Arc<Health>,
    conv: fn(f32) -> T,
) -> Result<Stream, String> {
    let channels = cfg.channels.max(1) as usize;
    let rate = cfg.sample_rate.0 as f32;
    let (mut l, mut r) = (vec![0f32; MAX_FRAMES], vec![0f32; MAX_FRAMES]);
    let h = health.clone();
    let callback = move |data: &mut [T], info: &cpal::OutputCallbackInfo| {
        // When this buffer's first sample is heard: now, plus the latency the sound card reports (its timestamps are
        // the stream's own, so only their difference is used: clock.rs)
        let ts = info.timestamp();
        let latency = ts.playback.duration_since(&ts.callback).unwrap_or_default();
        let heard = crate::clock::now_ns() + latency.as_nanos() as u64;
        let Ok(mut engine) = engine.lock() else { return };
        let Some(engine) = engine.as_mut() else {
            data.fill(conv(0.0));
            return;
        };
        let frames = data.len() / channels;
        h.timed(frames, rate, || {
            let mut done = 0;
            while done < frames {
                let n = (frames - done).min(MAX_FRAMES);
                let at = (done == 0).then_some(heard);
                engine.render_at(&mut l[..n], &mut r[..n], at);
                for i in 0..n {
                    let f = &mut data[(done + i) * channels..(done + i + 1) * channels];
                    f[0] = conv(l[i]);
                    if channels > 1 {
                        f[1] = conv(r[i]);
                    }
                }
                done += n;
            }
        });
    };
    // A device gone makes cpal's ALSA host call this over and over, as fast as it can: said once, counted always.
    // The watchdog (serve.rs) acts on the callbacks that stopped, not on this.
    let errors = move |e| {
        if health.errors.fetch_add(1, Ordering::Relaxed) == 0 {
            eprintln!("nightstudio-engine: sound output: {e}");
        }
    };
    device.build_output_stream(cfg, callback, errors, None).map_err(|e| e.to_string())
}

/// RATE when one of the device's ranges has it, else the device's default
fn pick_rate(ranges: &[(u32, u32)], default: u32) -> u32 {
    if ranges.iter().any(|&(lo, hi)| lo <= RATE && RATE <= hi) {
        RATE
    } else {
        default
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pipewires_rate_is_asked_for_when_the_device_has_it() {
        // PipeWire's ALSA plugin: any rate, where cpal's default is 44.1 kHz
        assert_eq!(pick_rate(&[(1, 384000)], 44100), 48000);
        // A device without it keeps its own
        assert_eq!(pick_rate(&[(44100, 44100)], 44100), 44100);
        assert_eq!(pick_rate(&[], 44100), 44100);
    }

    #[test]
    fn a_period_is_about_five_ms() {
        // Not the 64 frames (1.5 ms) a 256-frame buffer gave, which the whole sound chain then ran at (#5315)
        let ms = PERIOD_FRAMES as f32 / RATE as f32 * 1000.0;
        assert!((4.0..=11.0).contains(&ms), "{ms} ms");
    }
}
