// The sound card: the default output (PipeWire, through its ALSA plugin), with a small buffer so a key pressed or a
// note drawn sounds at once. The engine renders straight into its callback.
use crate::engine::Engine;
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{BufferSize, Device, SampleFormat, SampleRate, SizedSample, Stream, StreamConfig};
use std::sync::{Arc, Mutex};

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

pub struct Output {
    pub _stream: Stream,
    pub sample_rate: u32,
    pub device: String,
}

/// The engine is made once a stream has opened and its rate is known: `make` gets it and returns the engine the
/// stream will own
pub fn open(make: impl FnOnce(f32) -> Engine) -> Result<Output, String> {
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
        match build(&device, c, format, slot.clone()) {
            Ok(stream) => {
                let sample_rate = c.sample_rate.0;
                if let Ok(mut s) = slot.lock() {
                    *s = Some(make(sample_rate as f32));
                }
                stream.play().map_err(|e| e.to_string())?;
                return Ok(Output { _stream: stream, sample_rate, device: name });
            }
            Err(e) => failed = e,
        }
    }
    Err(failed)
}

fn build(
    device: &Device,
    cfg: &StreamConfig,
    format: SampleFormat,
    engine: Arc<Mutex<Option<Engine>>>,
) -> Result<Stream, String> {
    match format {
        SampleFormat::F32 => stream::<f32>(device, cfg, engine, |x| x),
        SampleFormat::I16 => stream::<i16>(device, cfg, engine, |x| (x.clamp(-1.0, 1.0) * 32767.0) as i16),
        SampleFormat::I32 => stream::<i32>(device, cfg, engine, |x| (x.clamp(-1.0, 1.0) as f64 * 2147483647.0) as i32),
        other => Err(format!("Unsupported sample format {other}")),
    }
}

fn stream<T: SizedSample + Send + 'static>(
    device: &Device,
    cfg: &StreamConfig,
    engine: Arc<Mutex<Option<Engine>>>,
    conv: fn(f32) -> T,
) -> Result<Stream, String> {
    let channels = cfg.channels.max(1) as usize;
    let (mut l, mut r) = (vec![0f32; MAX_FRAMES], vec![0f32; MAX_FRAMES]);
    let callback = move |data: &mut [T], _: &cpal::OutputCallbackInfo| {
        let Ok(mut engine) = engine.lock() else { return };
        let Some(engine) = engine.as_mut() else {
            data.fill(conv(0.0));
            return;
        };
        let frames = data.len() / channels;
        let mut done = 0;
        while done < frames {
            let n = (frames - done).min(MAX_FRAMES);
            engine.render(&mut l[..n], &mut r[..n]);
            for i in 0..n {
                let f = &mut data[(done + i) * channels..(done + i + 1) * channels];
                f[0] = conv(l[i]);
                if channels > 1 {
                    f[1] = conv(r[i]);
                }
            }
            done += n;
        }
    };
    device
        .build_output_stream(cfg, callback, |e| eprintln!("nightstudio-engine: sound output: {e}"), None)
        .map_err(|e| e.to_string())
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
