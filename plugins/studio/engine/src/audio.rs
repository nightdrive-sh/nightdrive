// The sound card: the default output (PipeWire, through its ALSA plugin), with a small buffer so a key pressed or a
// note drawn sounds at once. The engine renders straight into its callback.
use crate::engine::Engine;
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{BufferSize, Device, SampleFormat, SizedSample, Stream, StreamConfig};
use std::sync::{Arc, Mutex};

/// Frames per callback asked for: ~5 ms at 48 kHz. The system may give another size; the engine takes any.
const BUFFER_FRAMES: u32 = 256;
const MAX_FRAMES: usize = 8192;

pub struct Output {
    pub _stream: Stream,
    pub sample_rate: u32,
    pub device: String,
}

/// The engine is made once the rate is known: `make` gets it and returns the engine the stream will own
pub fn open(make: impl FnOnce(f32) -> Engine) -> Result<Output, String> {
    let host = cpal::default_host();
    let device = host.default_output_device().ok_or("No sound output found")?;
    let name = device.name().unwrap_or_else(|_| "Output".into());
    let supported = device.default_output_config().map_err(|e| e.to_string())?;
    let format = supported.sample_format();
    let config: StreamConfig = supported.into();
    let sample_rate = config.sample_rate.0;
    // Only the audio thread ever locks it: the mutex is there because a stream that fails to open must hand the
    // engine on to the next try, not for sharing
    let engine = Arc::new(Mutex::new(make(sample_rate as f32)));

    // A small buffer first; a device that refuses it gets its own default
    let mut small = config.clone();
    small.buffer_size = BufferSize::Fixed(BUFFER_FRAMES);
    let stream = match build(&device, &small, format, engine.clone()) {
        Ok(s) => s,
        Err(_) => build(&device, &config, format, engine).map_err(|e| e.to_string())?,
    };
    stream.play().map_err(|e| e.to_string())?;
    Ok(Output { _stream: stream, sample_rate, device: name })
}

fn build(
    device: &Device,
    cfg: &StreamConfig,
    format: SampleFormat,
    engine: Arc<Mutex<Engine>>,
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
    engine: Arc<Mutex<Engine>>,
    conv: fn(f32) -> T,
) -> Result<Stream, String> {
    let channels = cfg.channels.max(1) as usize;
    let (mut l, mut r) = (vec![0f32; MAX_FRAMES], vec![0f32; MAX_FRAMES]);
    let callback = move |data: &mut [T], _: &cpal::OutputCallbackInfo| {
        let Ok(mut engine) = engine.lock() else { return };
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
