// soundlane-engine: the sound of Soundlane, Nightdrive's music app. It works without the window too.
//
//   soundlane-engine serve               the engine the window runs: JSON lines on stdin and stdout (docs/protocol.md)
//   soundlane-engine render SONG WAV     a .soundlane song to a WAV file
//   soundlane-engine demo SONG           writes the demo song (also the window's first song)
#[cfg(test)]
mod alloc_test;
mod audio;
mod control;
mod demo;
mod drums;
mod dsp;
mod engine;
mod fx;
mod instrument;
mod midi;
mod project;
mod render;
mod sampled;
mod serve;
mod synth;
mod synth_map;

use std::process::ExitCode;
use std::sync::Arc;

fn usage() -> ExitCode {
    eprintln!("usage: soundlane-engine serve | render SONG.soundlane OUT.wav | demo SONG.soundlane");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        [] | ["serve"] => {
            serve::run();
            ExitCode::SUCCESS
        }
        ["render", song, wav] => {
            let p: project::Project = match std::fs::read_to_string(song)
                .map_err(|e| e.to_string())
                .and_then(|s| serde_json::from_str(&s).map_err(|e| e.to_string()))
            {
                Ok(p) => p,
                Err(e) => {
                    eprintln!("soundlane-engine: {song}: {e}");
                    return ExitCode::FAILURE;
                }
            };
            let bank = sampled::SoundBank::find().map(Arc::new);
            if bank.is_none() {
                eprintln!("soundlane-engine: no SoundFont found: sampled instruments play on the synth");
            }
            let samples = render::render(&p, bank);
            match render::write_wav(wav, &samples) {
                Ok(()) => ExitCode::SUCCESS,
                Err(e) => {
                    eprintln!("soundlane-engine: {wav}: {e}");
                    ExitCode::FAILURE
                }
            }
        }
        ["demo", song] => match serve::save(song, &demo::song()) {
            Ok(()) => ExitCode::SUCCESS,
            Err(e) => {
                eprintln!("soundlane-engine: {song}: {e}");
                ExitCode::FAILURE
            }
        },
        _ => usage(),
    }
}
