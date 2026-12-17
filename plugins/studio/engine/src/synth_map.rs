// The synth's few plain-word controls (project::SynthParams: Wave, Bright, Shape, Length, Width, Motion, Bite) turned
// into the many numbers a subtractive synth runs on. This mapping is the synth's design: each control moves several
// parameters together the way a sound designer would, so any setting sounds like an instrument and none needs another
// to make sense. The rows' knobs (#5364, synth_rows.rs) then set any of those numbers outright: a song or preset with
// none plays exactly as the macros make it.
use crate::project::SynthParams;
use crate::synth_rows;

#[derive(Clone, Copy, Debug)]
pub struct Mapped {
    pub wave: f32,
    pub unison: usize,
    pub detune_cents: f32,
    pub spread: f32,
    pub sub: f32,
    /// The filter's cutoff at middle C, and how far it follows the note (1 = an octave per octave)
    pub cutoff: f32,
    pub key_track: f32,
    pub res_k: f32,
    pub attack: f32,
    pub decay: f32,
    pub sustain: f32,
    pub release: f32,
    /// The filter's own envelope: how many octaves it opens at the note's start, and how fast it closes
    pub fenv_oct: f32,
    pub fenv_decay: f32,
    /// The filter's own attack (it opens over this, then closes over fenv_decay)
    pub fenv_attack: f32,
    /// Each row's wobble (an LFO of its own: the macros run the vibrato's and the filter's at one rate, in step)
    pub filter_hz: f32,
    pub lfo_filter_oct: f32,
    pub vib_hz: f32,
    pub vibrato_cents: f32,
    /// The vibrato's fade in from the note's start, in seconds (0: at once)
    pub vib_fade: f32,
    /// Tremolo: how deep (0–1 of the level) and how fast
    pub trem_depth: f32,
    pub trem_hz: f32,
    /// The pitch a note starts off by (semitones) and the time it slides home in
    pub bend: f32,
    pub bend_time: f32,
    /// How far the wave moves over the note (−1–1 of Wave's range) and over how long
    pub shift: f32,
    pub shift_time: f32,
    pub noise: f32,
    /// The voice swinging left and right: how far (0–1) and how fast
    pub pan_wobble: f32,
    pub pan_hz: f32,
    pub drive: f32,
    pub glide: f32,
    pub octave: i32,
    pub mono: bool,
    /// Harder playing: louder, and the filter's envelope opening further
    pub vel_amp: bool,
    pub vel_bright: bool,
    /// What the mod wheel does: 0 vibrato, 1 brighter, 2 wider
    pub wheel: u8,
}

pub const MAX_UNISON: usize = 5;

fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

pub fn map(p: &SynthParams) -> Mapped {
    let c = |v: f32| v.clamp(0.0, 1.0);
    let (shape, length, bright, bite, width, motion) =
        (c(p.shape), c(p.length), c(p.bright), c(p.bite), c(p.width), c(p.motion));

    // Length scales every time in the envelope, from about a fifth to five and a half times the middle setting
    let m = 2f32.powf((length - 0.5) * 5.0);
    // Shape: the first half goes from a pluck (no sustain, a quick decay) to an organ (full sustain); the second half
    // from the organ to a pad (a slow swell and a long tail)
    let (attack, decay, sustain, release) = if shape <= 0.5 {
        let u = shape * 2.0;
        (0.002 + 0.008 * u, (0.25 + 0.6 * (1.0 - u)) * m, u.powf(1.5), (0.06 + 0.25 * u) * m)
    } else {
        let u = (shape - 0.5) * 2.0;
        (0.005 + 1.2 * u * u * m.sqrt(), 0.5 * m, 1.0 - 0.25 * u, (0.3 + 1.7 * u) * m)
    };

    let lfo_hz = 0.4 + motion * 5.5;
    let mut m = Mapped {
        wave: c(p.wave),
        unison: (1 + (width * 4.0).round() as usize).min(MAX_UNISON),
        detune_cents: width * 22.0,
        spread: width,
        sub: c(p.sub),
        // 60 Hz to ~19 kHz across the knob, on a log scale as the ear hears it
        cutoff: 60.0 * 2f32.powf(bright * 8.3),
        key_track: 0.6,
        // Bite adds a little resonance with the drive, so a snappy sound also gets the filter's edge
        res_k: (2.0 - 1.85 * c(p.resonance).powf(0.7) - 0.35 * bite).max(0.3),
        attack,
        decay,
        sustain,
        release,
        fenv_oct: bite * 4.5,
        fenv_decay: lerp(0.08, 0.6, length),
        fenv_attack: attack.min(0.05),
        filter_hz: lfo_hz,
        lfo_filter_oct: motion * 2.0,
        vib_hz: lfo_hz,
        vibrato_cents: motion.powf(1.5) * 25.0,
        vib_fade: 0.0,
        trem_depth: 0.0,
        trem_hz: lfo_hz,
        bend: 0.0,
        bend_time: 0.08,
        shift: 0.0,
        shift_time: 1.0,
        noise: 0.0,
        pan_wobble: 0.0,
        pan_hz: lfo_hz,
        drive: 1.0 + bite * bite * 8.0,
        glide: c(p.glide).powi(2) * 0.4,
        octave: p.octave.clamp(-3, 3),
        mono: p.mono,
        vel_amp: p.vel_loud,
        vel_bright: p.vel_bright,
        wheel: p.wheel.min(2),
    };
    synth_rows::apply(p, &mut m);
    m
}
