// What every instrument of a track does (Studio's synth, its FM synth, a drum kit, a SoundFont instrument), and how a track's settings
// pick one.
use crate::drums::{self, DrumMachine};
use crate::fm::Fm;
use crate::project::{FmParams, Kind, SoundParams, SynthParams, Track};
use crate::pieces::Pieces;
use crate::sampled::{Sampled, SoundBank};
use crate::synth::Synth;

pub trait Instrument: Send {
    fn note_on(&mut self, key: u8, vel: u8);
    fn note_off(&mut self, key: u8);
    /// hard: silence now (stop pressed twice, a new song); else let the notes fade as if let go
    fn all_off(&mut self, hard: bool);
    /// Writes (not adds) the next block of sound into l and r
    fn render(&mut self, l: &mut [f32], r: &mut [f32]);
    fn set_synth(&mut self, _p: &SynthParams) {}
    /// A sampled track's knobs; the other instruments have none
    fn set_sound(&mut self, _p: &SoundParams) {}
    /// The FM synth's controls
    fn set_fm(&mut self, _p: &FmParams) {}
    /// A drum kit's pieces' own levels and places (#5431); the other instruments have none
    fn set_pieces(&mut self, _p: &Pieces) {}
    /// The mod wheel, 0–1 (only the synth does anything with it, #5364)
    fn wheel(&mut self, _v: f32) {}
    /// The pitch wheel, in semitones (±dsp::PITCH_WHEEL_SEMIS); a drum kit doesn't bend (#5372)
    fn bend(&mut self, _semis: f32) {}
}

/// A track's instrument, built anew when its kind, kit or program changes (Track::instrument_key). Without the
/// SoundFont, sampled tracks and kits fall back on the synth and the 909, so a song still plays.
pub fn build(t: &Track, sr: f32, bank: Option<&SoundBank>) -> Box<dyn Instrument> {
    match t.kind {
        Kind::Synth => Box::new(Synth::new(&t.synth, sr)),
        Kind::Fm => Box::new(Fm::new(&t.fm, sr)),
        Kind::Drums => match drums::sampled_kit(&t.kit) {
            Some(program) => match bank {
                Some(b) => Box::new(Sampled::new(b, sr, program, true)),
                None => Box::new(DrumMachine::new("909", sr)),
            },
            None => Box::new(DrumMachine::new(&t.kit, sr)),
        },
        Kind::Sampled => match bank {
            Some(b) => Box::new(Sampled::new(b, sr, t.program, false)),
            None => Box::new(Synth::new(&t.synth, sr)),
        },
        // Its clips are its sound (clips.rs)
        Kind::Audio => Box::new(crate::clips::Silent),
    }
}
