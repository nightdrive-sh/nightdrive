// Small building blocks the instruments and effects share: a state-variable filter, band-limited oscillator shapes,
// noise and an envelope. Kept apart so synth.rs and drums.rs hold only what makes their own sound.
use std::f32::consts::PI;

/// Zavalishin's topology-preserving state-variable filter: stable however fast its cutoff moves, which a synth's
/// filter envelope and wobble need (a plain biquad clicks and blows up there).
#[derive(Clone, Copy, Default)]
pub struct Svf {
    ic1: f32,
    ic2: f32,
    a1: f32,
    a2: f32,
    a3: f32,
    k: f32,
}

pub struct SvfOut {
    pub low: f32,
    pub band: f32,
    pub high: f32,
}

impl Svf {
    /// `k` is 1/Q: 2 is no resonance, towards 0 it rings
    pub fn set(&mut self, cutoff: f32, k: f32, sr: f32) {
        let fc = cutoff.clamp(16.0, sr * 0.45);
        let g = (PI * fc / sr).tan();
        self.k = k;
        self.a1 = 1.0 / (1.0 + g * (g + k));
        self.a2 = g * self.a1;
        self.a3 = g * self.a2;
    }
    #[inline]
    pub fn tick(&mut self, v0: f32) -> SvfOut {
        let v3 = v0 - self.ic2;
        let v1 = self.a1 * self.ic1 + self.a2 * v3;
        let v2 = self.ic2 + self.a2 * self.ic1 + self.a3 * v3;
        self.ic1 = 2.0 * v1 - self.ic1;
        self.ic2 = 2.0 * v2 - self.ic2;
        SvfOut { low: v2, band: v1, high: v0 - self.k * v1 - v2 }
    }
    pub fn reset(&mut self) {
        self.ic1 = 0.0;
        self.ic2 = 0.0;
    }
    /// Its state put to 0 once far below hearing: a filter in a feedback path (a delay's repeats) otherwise settles
    /// into subnormal numbers for ever, which some CPUs work through many times slower (#5299)
    pub fn flush(&mut self) {
        if self.ic1.abs() < 1e-15 {
            self.ic1 = 0.0;
        }
        if self.ic2.abs() < 1e-15 {
            self.ic2 = 0.0;
        }
    }
}

/// The step a hard edge needs smoothed, so saws and squares don't alias into a hiss at high notes
#[inline]
fn poly_blep(t: f32, dt: f32) -> f32 {
    if t < dt {
        let t = t / dt;
        t + t - t * t - 1.0
    } else if t > 1.0 - dt {
        let t = (t - 1.0) / dt;
        t * t + t + t + 1.0
    } else {
        0.0
    }
}

#[inline]
pub fn sine(ph: f32) -> f32 {
    (ph * 2.0 * PI).sin()
}
#[inline]
pub fn triangle(ph: f32) -> f32 {
    1.0 - 4.0 * (ph - 0.5).abs()
}
#[inline]
pub fn saw(ph: f32, dt: f32) -> f32 {
    2.0 * ph - 1.0 - poly_blep(ph, dt)
}
#[inline]
pub fn square(ph: f32, dt: f32) -> f32 {
    let s = if ph < 0.5 { 1.0 } else { -1.0 };
    s + poly_blep(ph, dt) - poly_blep((ph + 0.5).fract(), dt)
}

/// One knob from sine through triangle and saw to square: each step a crossfade between two neighbours, so turning it
/// changes the sound smoothly rather than in four jumps
#[inline]
pub fn morph(wave: f32, ph: f32, dt: f32) -> f32 {
    let x = wave.clamp(0.0, 1.0) * 3.0;
    let i = (x as usize).min(2);
    let f = x - i as f32;
    let shape = |n: usize| match n {
        0 => sine(ph),
        1 => triangle(ph),
        2 => saw(ph, dt),
        _ => square(ph, dt),
    };
    if f < 0.001 {
        shape(i)
    } else if f > 0.999 {
        shape(i + 1)
    } else {
        shape(i) * (1.0 - f) + shape(i + 1) * f
    }
}

/// xorshift: white noise without a dependency, the same each run (renders come out the same)
#[derive(Clone, Copy)]
pub struct Noise(u32);
impl Noise {
    pub fn new(seed: u32) -> Self {
        Noise(seed.max(1))
    }
    #[inline]
    pub fn next(&mut self) -> f32 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.0 = x;
        (x as f32 / u32::MAX as f32) * 2.0 - 1.0
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Stage {
    Idle,
    Attack,
    Decay,
    Release,
}

/// Attack (linear), then decay towards the sustain level and release towards silence (exponential, as the ear hears
/// a fade). Times are in seconds; set() may come while it runs.
#[derive(Clone, Copy)]
pub struct Env {
    pub stage: Stage,
    pub level: f32,
    attack_step: f32,
    decay_coef: f32,
    release_coef: f32,
    sustain: f32,
}

impl Default for Env {
    fn default() -> Self {
        Env { stage: Stage::Idle, level: 0.0, attack_step: 1.0, decay_coef: 0.0, release_coef: 0.0, sustain: 0.0 }
    }
}

/// The per-sample factor that leaves ~1/1000 (-60 dB) after `secs`
pub fn fall_coef(secs: f32, sr: f32) -> f32 {
    (-6.9 / (secs.max(0.0005) * sr)).exp()
}

impl Env {
    pub fn set(&mut self, attack: f32, decay: f32, sustain: f32, release: f32, sr: f32) {
        self.attack_step = 1.0 / (attack.max(0.0005) * sr);
        self.decay_coef = fall_coef(decay, sr);
        self.release_coef = fall_coef(release, sr);
        self.sustain = sustain.clamp(0.0, 1.0);
    }
    pub fn gate_on(&mut self) {
        self.stage = Stage::Attack;
    }
    pub fn gate_off(&mut self) {
        if self.stage != Stage::Idle {
            self.stage = Stage::Release;
        }
    }
    #[inline]
    pub fn tick(&mut self) -> f32 {
        match self.stage {
            Stage::Idle => {}
            Stage::Attack => {
                self.level += self.attack_step;
                if self.level >= 1.0 {
                    self.level = 1.0;
                    self.stage = Stage::Decay;
                }
            }
            Stage::Decay => {
                self.level = self.sustain + (self.level - self.sustain) * self.decay_coef;
                if self.sustain <= 0.0 && self.level < 1e-4 {
                    self.level = 0.0;
                    self.stage = Stage::Idle;
                }
            }
            Stage::Release => {
                self.level *= self.release_coef;
                if self.level < 1e-4 {
                    self.level = 0.0;
                    self.stage = Stage::Idle;
                }
            }
        }
        self.level
    }
    pub fn idle(&self) -> bool {
        self.stage == Stage::Idle
    }
}

pub fn key_hz(key: f32) -> f32 {
    440.0 * 2f32.powf((key - 69.0) / 12.0)
}

/// Equal-power pan, -1 left … 1 right
pub fn pan_gains(pan: f32) -> (f32, f32) {
    let a = (pan.clamp(-1.0, 1.0) + 1.0) * 0.25 * PI;
    (a.cos(), a.sin())
}

/// How far a keyboard's pitch wheel bends at either end, in semitones: General MIDI's default, which the SoundFont
/// player uses too (#5372)
pub const PITCH_WHEEL_SEMIS: f32 = 2.0;
/// The time a wheel's move takes to be heard in full. Many keyboards send it in 7-bit steps, 3 cents each, heard as a
/// staircase if taken at once
const PITCH_WHEEL_GLIDE: f32 = 0.03;

/// A pitch wheel's bend (semitones), the sound following where the wheel is a block at a time (#5372)
#[derive(Clone, Copy, Default)]
pub struct WheelBend {
    target: f32,
    now: f32,
}

impl WheelBend {
    pub fn set(&mut self, semis: f32) {
        self.target = semis.clamp(-PITCH_WHEEL_SEMIS, PITCH_WHEEL_SEMIS);
    }

    /// Back to no bend at once (a hard stop)
    pub fn reset(&mut self) {
        *self = WheelBend::default();
    }

    /// The bend for the next `n` samples
    pub fn next(&mut self, n: usize, sr: f32) -> f32 {
        if self.now != self.target {
            self.now = self.target + (self.now - self.target) * fall_coef(PITCH_WHEEL_GLIDE, sr).powi(n as i32);
            if (self.now - self.target).abs() < 1e-4 {
                self.now = self.target;
            }
        }
        self.now
    }
}
