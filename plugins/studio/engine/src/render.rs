// A song rendered faster than real time into a WAV file (Export, and `nightstudio-engine render`): the same engine as live,
// fed from a loop here instead of the sound card.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared, TEMPO_MAX, TEMPO_MIN};
use crate::project::{Kind, Project};
use crate::sampled::SoundBank;
use std::io::{BufWriter, Write};
use std::sync::Arc;

pub const SAMPLE_RATE: u32 = 48000;
/// After the last bar: room for the notes' release, past what the effects' own tails add (below)
const TAIL_SECS: f64 = 2.5;
const BLOCK: usize = 512;

/// Renders the whole song once (not the loop) and returns the interleaved stereo samples
pub fn render(p: &Project, bank: Option<Arc<SoundBank>>) -> Vec<f32> {
    render_in(p, bank, None)
}

/// The same, an audio track's clips' files found in `dir` (the songs' folder: #5318)
pub fn render_in(p: &Project, bank: Option<Arc<SoundBank>>, dir: Option<&std::path::Path>) -> Vec<f32> {
    let sr = SAMPLE_RATE as f32;
    let (control_ends, engine_ends) = engine::link();
    let mut engine = Engine::new(sr, engine_ends, Arc::new(Shared::default()));
    let mut control = Control::new(control_ends, sr, bank);
    if let Some(d) = dir {
        control.clips.dir = d.to_path_buf();
    }
    // No loop: the song plays to its end and on through the tail, which the engine sees as silence
    // The tempo as the engine plays it (engine.rs clamps it): a hand-edited 0 made the length infinite, and Vec's
    // capacity overflowed; 600 was played at 400 and cut short
    let mut song = p.clone();
    song.tempo = song.tempo.clamp(TEMPO_MIN, TEMPO_MAX);
    let p = &song.clone();
    // A sampled track's Release lengthens its notes' tails by up to 5 s, an FM track's bell or pad rings for its own
    // release (up to ~10 s at the longest Length), and a track's own Delay and Reverb after them: room for the longest
    let extra = p
        .tracks
        .iter()
        .map(|t| {
            let inst = match t.kind {
                Kind::Sampled => crate::sampled_shape::release_extra(&t.sound) as f64,
                Kind::Fm => (crate::fm_map::map(&t.fm).release as f64 - 1.0).max(0.0),
                _ => 0.0,
            };
            // The track's own echoes and room ring on after that (#5299)
            // A note group's after its last note, through the track's after that (#5367)
            inst + crate::note_fx::tail_secs(t, p.tempo)
                + crate::fx_chain::tail_secs(&crate::fx_chain::settings_of(&t.effects), p.tempo)
        })
        .fold(0.0, f64::max);
    // The master's effects ring on after the tracks' (#5382)
    let master = crate::fx_chain::tail_secs(&crate::fx_chain::settings_of(&p.effects), p.tempo);
    let tail_secs = TAIL_SECS + extra + master;
    let tail_beats = tail_secs * p.tempo / 60.0;
    song.loop_start = 0.0;
    song.loop_end = p.song_beats() + tail_beats + 1.0;
    song.bars += (tail_beats / p.beats_per_bar.max(1) as f64).ceil() as u32 + 1;
    control.set_project(&song);
    control.send(Cmd::Play(0.0));
    let frames = ((p.song_beats() * 60.0 / p.tempo + tail_secs) * sr as f64) as usize;
    let mut out = Vec::with_capacity(frames * 2);
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    let mut done = 0;
    while done < frames {
        let n = BLOCK.min(frames - done);
        engine.render(&mut l[..n], &mut r[..n]);
        for i in 0..n {
            out.push(l[i]);
            out.push(r[i]);
        }
        done += n;
    }
    out
}

/// 16-bit stereo PCM, which every player and editor opens
pub fn write_wav(path: &str, samples: &[f32]) -> std::io::Result<()> {
    let tmp = format!("{path}.part");
    {
        let mut w = BufWriter::new(std::fs::File::create(&tmp)?);
        let data_len = (samples.len() * 2) as u32;
        w.write_all(b"RIFF")?;
        w.write_all(&(36 + data_len).to_le_bytes())?;
        w.write_all(b"WAVEfmt ")?;
        w.write_all(&16u32.to_le_bytes())?;
        w.write_all(&1u16.to_le_bytes())?; // PCM
        w.write_all(&2u16.to_le_bytes())?; // stereo
        w.write_all(&SAMPLE_RATE.to_le_bytes())?;
        w.write_all(&(SAMPLE_RATE * 4).to_le_bytes())?;
        w.write_all(&4u16.to_le_bytes())?;
        w.write_all(&16u16.to_le_bytes())?;
        w.write_all(b"data")?;
        w.write_all(&data_len.to_le_bytes())?;
        for s in samples {
            let v = (s.clamp(-1.0, 1.0) * 32767.0) as i16;
            w.write_all(&v.to_le_bytes())?;
        }
        w.flush()?;
    }
    std::fs::rename(tmp, path)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn song(tempo: f64) -> Project {
        serde_json::from_value(serde_json::json!({ "tempo": tempo, "bars": 1, "beatsPerBar": 4 })).unwrap()
    }

    #[test]
    fn a_tempo_out_of_range_renders_as_the_engine_plays_it() {
        let frames = |t: f64| render(&song(t), None).len() / 2;
        let at = |bpm: f64| ((4.0 * 60.0 / bpm + TAIL_SECS) * SAMPLE_RATE as f64) as usize;
        assert_eq!(frames(0.0), at(TEMPO_MIN));
        assert_eq!(frames(600.0), at(TEMPO_MAX));
    }
}
