// A track's effects (#5299) by kind: each one's knobs in order, their values when a song leaves one out, and the
// object that makes its sound. The window's app/effects.js names the same knobs and gives the presets (fx_test.rs holds
// the two together). Every knob is 0–1, named for what is heard; fx_tone.rs, fx_mod.rs and fx_space.rs turn them into
// cutoffs, times and gains.
use crate::fx_mod::{Chorus, Flanger, Phaser};
use crate::fx_space::{TrackDelay, TrackReverb};
use crate::fx_tone::{Bitcrusher, Compressor, Drive, Eq, Filter};

/// The most knobs an effect has
pub const KNOBS: usize = 5;
pub type Knobs = [f32; KNOBS];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FxKind {
    Eq,
    Compressor,
    Drive,
    Chorus,
    Phaser,
    Flanger,
    Filter,
    Bitcrusher,
    Delay,
    Reverb,
}

pub const ALL: [FxKind; 10] = [
    FxKind::Eq,
    FxKind::Compressor,
    FxKind::Drive,
    FxKind::Chorus,
    FxKind::Phaser,
    FxKind::Flanger,
    FxKind::Filter,
    FxKind::Bitcrusher,
    FxKind::Delay,
    FxKind::Reverb,
];

impl FxKind {
    /// Its `type` in the song
    pub fn id(self) -> &'static str {
        match self {
            FxKind::Eq => "eq",
            FxKind::Compressor => "compressor",
            FxKind::Drive => "drive",
            FxKind::Chorus => "chorus",
            FxKind::Phaser => "phaser",
            FxKind::Flanger => "flanger",
            FxKind::Filter => "filter",
            FxKind::Bitcrusher => "bitcrusher",
            FxKind::Delay => "delay",
            FxKind::Reverb => "reverb",
        }
    }

    pub fn from_id(id: &str) -> Option<FxKind> {
        ALL.iter().copied().find(|k| k.id() == id)
    }

    /// Its knobs' names, in the order the effect reads them
    pub fn knobs(self) -> &'static [&'static str] {
        match self {
            FxKind::Eq => &["low", "mid", "focus", "high"],
            FxKind::Compressor => &["amount", "punch", "release", "mix"],
            FxKind::Drive => &["drive", "tone", "character", "mix"],
            FxKind::Chorus => &["depth", "speed", "width", "mix"],
            FxKind::Phaser | FxKind::Flanger => &["depth", "speed", "feedback", "mix"],
            FxKind::Filter => &["cutoff", "resonance", "type", "motion", "speed"],
            FxKind::Bitcrusher => &["crush", "downsample", "mix"],
            FxKind::Delay => &["time", "feedback", "tone", "spread", "mix"],
            FxKind::Reverb => &["size", "decay", "tone", "mix"],
        }
    }

    /// A knob a song leaves out: the effect's first preset in app/effects.js, what "+ Effect" adds (fx_test.rs checks)
    pub fn defaults(self) -> Knobs {
        match self {
            FxKind::Eq => [0.5, 0.5, 0.5, 0.5, 0.0],
            FxKind::Compressor => [0.3, 0.4, 0.5, 1.0, 0.0],
            FxKind::Drive => [0.25, 0.65, 0.0, 1.0, 0.0],
            FxKind::Chorus => [0.3, 0.3, 0.6, 0.4, 0.0],
            FxKind::Phaser => [0.6, 0.2, 0.3, 0.5, 0.0],
            FxKind::Flanger => [0.6, 0.25, 0.5, 0.5, 0.0],
            FxKind::Filter => [0.6, 0.15, 0.0, 0.0, 0.4],
            FxKind::Bitcrusher => [0.45, 0.3, 1.0, 0.0, 0.0],
            FxKind::Delay => [0.3, 0.35, 0.6, 0.0, 0.3],
            FxKind::Reverb => [0.35, 0.35, 0.55, 0.25, 0.0],
        }
    }

    /// Built on the control side: the delay lines and reverb's combs are allocated here, never on the audio thread
    pub fn build(self, sr: f32) -> Box<dyn Effect> {
        match self {
            FxKind::Eq => Box::new(Eq::new(sr)),
            FxKind::Compressor => Box::new(Compressor::new(sr)),
            FxKind::Drive => Box::new(Drive::new(sr)),
            FxKind::Chorus => Box::new(Chorus::new(sr)),
            FxKind::Phaser => Box::new(Phaser::new(sr)),
            FxKind::Flanger => Box::new(Flanger::new(sr)),
            FxKind::Filter => Box::new(Filter::new(sr)),
            FxKind::Bitcrusher => Box::new(Bitcrusher::new(sr)),
            FxKind::Delay => Box::new(TrackDelay::new(sr)),
            FxKind::Reverb => Box::new(TrackReverb::new(sr)),
        }
    }
}

/// What every track effect does. `set` comes at the start of a block whenever its knobs have moved (they glide there:
/// fx_chain.rs) or the tempo changed, and turns them into coefficients; `process` works the block in place, at most
/// fx_chain::BLOCK samples, and ramps any gain it changed across the block, so a turn never steps.
pub trait Effect: Send {
    fn set(&mut self, k: &Knobs, tempo: f64);
    fn process(&mut self, l: &mut [f32], r: &mut [f32]);
    /// Silence its memory: the delay lines, the filters' state (a stop pressed twice, a NaN caught)
    fn clear(&mut self);
    /// n samples of silence not run (fx_chain.rs skips a chain gone quiet, #5324): an effect with an LFO moves it on
    /// as far, so its sweep comes back where it would have been
    fn skip(&mut self, _n: usize) {}
}

/// How long the effect keeps sounding after its input stops, for an export's tail (render.rs)
pub fn tail_secs(kind: FxKind, k: &Knobs, tempo: f64) -> f64 {
    match kind {
        FxKind::Delay => crate::fx_space::delay_tail(k, tempo),
        FxKind::Reverb => crate::fx_space::reverb_tail(k),
        _ => 0.0,
    }
}

/// How long the effect keeps sounding above −100 dB after a full-scale input stops: before fx_chain.rs skips it on
/// silence (#5324). Longer than tail_secs, which an export stops at −60 dB, as a skipped tail is cut rather than faded.
pub fn quiet_secs(kind: FxKind, k: &Knobs, tempo: f64) -> f64 {
    match kind {
        FxKind::Delay => crate::fx_space::delay_quiet(k, tempo),
        FxKind::Reverb => crate::fx_space::reverb_tail(k) * 100.0 / 60.0,
        _ => 0.0,
    }
}

/// A gain that moves across a block in a straight line, from where it was to where it is set: a changed mix or level
/// never steps from one sample to the next
#[derive(Clone, Copy, Default)]
pub struct Ramp {
    now: f32,
    step: f32,
    to: f32,
}

impl Ramp {
    pub fn at(v: f32) -> Self {
        Ramp { now: v, step: 0.0, to: v }
    }
    /// The target for the next block of n samples
    pub fn begin(&mut self, to: f32, n: usize) {
        self.to = to;
        self.step = if n > 0 { (to - self.now) / n as f32 } else { 0.0 };
    }
    #[inline]
    pub fn next(&mut self) -> f32 {
        self.now += self.step;
        self.now
    }
    /// At the block's end: exactly on the target, with no rounding left over
    pub fn end(&mut self) {
        self.now = self.to;
        self.step = 0.0;
    }
}

/// A feedback path's value, put to 0 once it is far below hearing: a decaying tail would otherwise go subnormal, which
/// some CPUs work through many times slower (#5299)
#[inline]
pub fn flush(x: f32) -> f32 {
    if x.abs() < 1e-15 {
        0.0
    } else {
        x
    }
}

/// lo · (hi/lo)^v: a knob over a range heard in ratios (a frequency, a rate)
#[inline]
pub fn exp_map(v: f32, lo: f32, hi: f32) -> f32 {
    lo * (hi / lo).powf(v.clamp(0.0, 1.0))
}
