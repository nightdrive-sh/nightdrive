// The FM synth's plain-word controls (project::FmParams: Tone, Shape, Bell, Length, Bite, Width, Motion) turned into
// the numbers four operators run on. The voice is two stacks, each a modulator driving a carrier: A is the body (its
// modulator near the note, with feedback for a saw's edge at high Tone), B the attack's tine (a modulator far above
// the note, ringing only at the start, as an electric piano's or a mallet's). This mapping is the instrument's design:
// each control moves several operators together the way a sound designer would, so any setting is an instrument and
// none needs another to make sense. A full operator editor is left out on purpose (#5289).
use crate::project::FmParams;

#[derive(Clone, Copy, Debug)]
pub struct Mapped {
    /// Frequencies against the note's: A's modulator, B's carrier and B's modulator (A's carrier is the note)
    pub ratio_a: f32,
    pub ratio_bc: f32,
    pub ratio_bm: f32,
    /// Peak modulation indices (radians) at full velocity: A's (its envelope's), B's tine and the hammer on A at onset
    pub index_a: f32,
    pub index_b: f32,
    pub hammer: f32,
    /// A's modulator fed back into itself: a sine towards a saw
    pub feedback: f32,
    /// B's share of the sound
    pub level_b: f32,
    /// How much a soft note is also darker (0: velocity changes only the loudness)
    pub vel_index: f32,
    pub attack: f32,
    pub decay: f32,
    pub sustain: f32,
    pub release: f32,
    /// A's modulator envelope: how the brightness moves through a note
    pub mod_attack: f32,
    pub mod_decay: f32,
    pub mod_sustain: f32,
    pub mod_release: f32,
    /// How fast the tine and the hammer fade
    pub tine_decay: f32,
    pub detune_cents: f32,
    pub spread: f32,
    pub lfo_hz: f32,
    pub vibrato_cents: f32,
    /// Amplitude wobble, 0–1; Width turns it into an auto-pan (the two sides out of phase)
    pub tremolo: f32,
    pub glide: f32,
    pub octave: i32,
    pub mono: bool,
}

fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

pub fn map(p: &FmParams) -> Mapped {
    let c = |v: f32| v.clamp(0.0, 1.0);
    let (tone, shape, bell, length, bite, width, motion) =
        (c(p.tone), c(p.shape), c(p.bell), c(p.length), c(p.bite), c(p.width), c(p.motion));

    // Length scales every time, from about a fifth to five and a half times the middle setting (as the synth's)
    let m = 2f32.powf((length - 0.5) * 5.0);
    // A struck sound let go stops as a piano's damper stops it; a bell has none, and rings on
    let ring = 1.0 + 5.0 * bell * bell;
    // Shape's first half goes from struck (a long natural decay, its brightness dying sooner than its loudness: a
    // piano's, a bell's) to held (an organ's); its second half from held to a swell whose brightness comes after its
    // loudness (brass, a pad)
    let (attack, decay, sustain, release, mod_attack, mod_decay, mod_sustain) = if shape <= 0.5 {
        let u = shape * 2.0;
        let (a, d, s) = (0.001 + 0.006 * u, (0.35 + 2.2 * (1.0 - u)) * m, u.powf(1.5));
        (a, d, s, (0.12 + 0.2 * u) * m * ring, a, d * lerp(0.3, 1.0, u), s)
    } else {
        let u = (shape - 0.5) * 2.0;
        let a = 0.007 + 0.9 * u * u * m.sqrt();
        (a, 0.6 * m, 1.0 - 0.2 * u, (0.32 + 1.6 * u) * m, a * (1.0 + 0.8 * u) + 0.02 * u, 0.6 * m, 0.85 - 0.25 * u)
    };

    Mapped {
        // Harmonic (1:1, every partial of the note) towards a bell's 1:3.5 and a carrier at an untuned partial
        ratio_a: 1.0 + 3.0 * bell.powf(1.4),
        ratio_bc: 1.0 + 1.76 * bell.powf(1.2),
        ratio_bm: lerp(14.0, 9.37, bell),
        index_a: 0.15 + 6.0 * tone.powf(1.5),
        index_b: 3.0 * bite.powf(0.8),
        hammer: 3.0 * bite * bite,
        feedback: ((tone - 0.55) / 0.45).max(0.0) * 0.9,
        level_b: 0.35 + 0.25 * bell,
        vel_index: 0.5 + 0.4 * bite,
        attack,
        decay,
        sustain,
        release,
        mod_attack,
        mod_decay,
        mod_sustain,
        mod_release: release,
        tine_decay: (0.06 + 0.25 * (1.0 - bite)) * m.powf(0.3),
        detune_cents: width * 7.0,
        spread: width,
        lfo_hz: 3.5 + motion * 3.0,
        vibrato_cents: motion * motion * 14.0,
        tremolo: motion * 0.6,
        glide: c(p.glide).powi(2) * 0.4,
        octave: p.octave.clamp(-3, 3),
        mono: p.mono,
    }
}
