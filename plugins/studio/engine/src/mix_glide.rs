// A track's mix levels as the audio thread applies them: its left and right gain (Volume and Pan) and its sends to the
// song's reverb and delay. Each glides to where it was set instead of jumping there: a level that steps from one
// sample to the next is a click, and a knob turned in steps (a drag sends one every few milliseconds, the wheel 3 % a
// notch) made a run of them, heard as crackle while the song played (#5315).
use crate::dsp::pan_gains;
use crate::engine::TrackMix;

/// About this long to a new level: short enough to follow a hand, long enough that the step isn't heard. A one-pole
/// glide, so it is 99 % there after ~4.6 times this.
pub const GLIDE_SECS: f32 = 0.005;
/// Closer than this to its target, a level is put on it: what is left is far below hearing, and a value creeping
/// towards its target for ever would go subnormal (slow on some CPUs)
const SNAP: f32 = 1e-6;

/// A track's Volume (0–1.5, past 1 for headroom) as a gain: squared, so the knob's travel follows loudness more
/// evenly than a straight line would
pub fn volume_gain(volume: f32) -> f32 {
    volume.clamp(0.0, 1.5).powi(2)
}

/// Left gain, right gain, reverb send, delay send: where the mix says they should be
pub fn targets(mix: &TrackMix) -> [f32; 4] {
    let g = volume_gain(mix.volume) * std::f32::consts::SQRT_2;
    let (pl, pr) = pan_gains(mix.pan);
    [g * pl, g * pr, mix.reverb, mix.delay]
}

#[derive(Clone, Copy, Debug)]
pub struct MixGlide {
    /// The levels the last sample was given
    pub now: [f32; 4],
}

impl MixGlide {
    /// A new track starts at its levels, not gliding up from silence
    pub fn at(mix: &TrackMix) -> Self {
        MixGlide { now: targets(mix) }
    }

    /// The share of the way to the target each sample goes, for a sample rate
    pub fn coef(sr: f32) -> f32 {
        1.0 - (-1.0 / (GLIDE_SECS * sr)).exp()
    }

    /// Whether every level is on its target: the block then needs no glide
    pub fn settled(&self, to: &[f32; 4]) -> bool {
        self.now == *to
    }

    /// One sample's step towards `to`: the levels for that sample
    #[inline]
    pub fn step(&mut self, to: &[f32; 4], coef: f32) -> [f32; 4] {
        for (n, t) in self.now.iter_mut().zip(to) {
            let d = t - *n;
            let next = *n + d * coef;
            // A step too small to change an f32 (near 1, any d under ~1e-5) would leave it a few ulps short for ever,
            // and the block never settled again: put on its target then too
            *n = if d.abs() < SNAP || next == *n { *t } else { next };
        }
        self.now
    }
}
