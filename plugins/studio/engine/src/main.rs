// nightstudio-engine: the sound of Studio, Nightdrive's music app. It works without the window too.
//
//   nightstudio-engine serve               the engine the window runs: JSON lines on stdin and stdout (docs/protocol.md)
//   nightstudio-engine render SONG WAV     a .studio song to a WAV file
//   nightstudio-engine demo SONG           writes the demo song (also the window's first song)
//   nightstudio-engine bench [SONG]        the audio thread's time per buffer against its budget, and an export's speed
mod a49;
mod a49_display;
mod a49_hid;
mod alloc_count;
#[cfg(test)]
mod alloc_test;
mod audio;
mod bench;
mod bench_demo;
mod bench_live;
mod capture;
mod click;
#[cfg(test)]
mod click_test;
mod clips;
#[cfg(test)]
mod clips_test;
mod clock;
mod control;
#[cfg(test)]
mod count_in_test;
mod demo;
#[cfg(test)]
mod demo_test;
mod drums;
mod dsp;
mod engine;
mod engine_msg;
mod engine_track;
mod fm;
mod fm_map;
#[cfg(test)]
mod fm_test;
mod fx;
mod fx_chain;
mod fx_kinds;
mod fx_mod;
#[cfg(test)]
mod fx_skip_test;
mod fx_space;
#[cfg(test)]
mod fx_test;
mod fx_tone;
mod health;
mod instrument;
#[cfg(test)]
mod knob_sweep_test;
mod launchkey;
mod lights;
#[cfg(test)]
mod master_fx_test;
#[cfg(test)]
mod meter_test;
mod midi;
mod mix_glide;
mod note_fx;
#[cfg(test)]
mod note_fx_test;
mod pieces;
#[cfg(test)]
mod pieces_test;
#[cfg(test)]
mod pitch_wheel_test;
mod project;
mod render;
#[cfg(test)]
mod regions_test;
mod ring;
mod rt;
mod sampled;
mod sampled_pieces;
mod sampled_shape;
#[cfg(test)]
mod sampled_test;
mod serve;
mod signals;
mod synth;
mod synth_map;
mod synth_rows;
#[cfg(test)]
mod synth_rows_test;
mod take;
#[cfg(test)]
mod volume_sweep_test;
mod wav;

use std::process::ExitCode;
use std::sync::Arc;

fn usage() -> ExitCode {
    eprintln!("usage: nightstudio-engine serve | render SONG.studio OUT.wav | demo SONG.studio | bench [SONG.studio] [--secs N] [--frames 128,256] [--each] [--live] [--json] [--save FILE]");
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
                    eprintln!("nightstudio-engine: {song}: {e}");
                    return ExitCode::FAILURE;
                }
            };
            let bank = sampled::SoundBank::find().map(Arc::new);
            if bank.is_none() {
                eprintln!("nightstudio-engine: no SoundFont found: sampled instruments play on the synth");
            }
            // An audio track's clips are found beside the song, as the window keeps them (#5318)
            let dir = std::path::Path::new(song).parent();
            let samples = render::render_in(&p, bank, dir);
            match render::write_wav(wav, &samples) {
                Ok(()) => ExitCode::SUCCESS,
                Err(e) => {
                    eprintln!("nightstudio-engine: {wav}: {e}");
                    ExitCode::FAILURE
                }
            }
        }
        ["demo", song] => match serve::save(song, &demo::song()) {
            Ok(()) => ExitCode::SUCCESS,
            Err(e) => {
                eprintln!("nightstudio-engine: {song}: {e}");
                ExitCode::FAILURE
            }
        },
        ["bench", ..] => match bench::main(&args[1..]) {
            Ok(()) => ExitCode::SUCCESS,
            Err(e) => {
                eprintln!("nightstudio-engine bench: {e}");
                ExitCode::from(2)
            }
        },
        _ => usage(),
    }
}
