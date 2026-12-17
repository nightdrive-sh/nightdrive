// The track effects that shape the tone (#5299): EQ, Filter, Drive, Bitcrusher and Compressor. Each knob is 0–1 and
// mapped here into units (app/effects.js SHOW gives the same numbers for the knobs' tooltips: change both together).
use crate::fx_chain::BLOCK;
use crate::fx_kinds::{exp_map, flush, Effect, Knobs, Ramp};
use std::f32::consts::PI;

/// Simper's state-variable filter with its outputs mixed (m0·in + m1·band + m2·low): one stable core for shelves, a
/// bell, and low-, band- and high-pass, however fast its coefficients move
#[derive(Clone, Copy, Default)]
struct Core {
    ic1: f32,
    ic2: f32,
    a1: f32,
    a2: f32,
    a3: f32,
    m: [f32; 3],
}

impl Core {
    fn coefs(&mut self, g: f32, k: f32, m: [f32; 3]) {
        self.a1 = 1.0 / (1.0 + g * (g + k));
        self.a2 = g * self.a1;
        self.a3 = g * self.a2;
        self.m = m;
    }
    #[inline]
    fn tick(&mut self, v0: f32) -> f32 {
        let v3 = v0 - self.ic2;
        let v1 = self.a1 * self.ic1 + self.a2 * v3;
        let v2 = self.ic2 + self.a2 * self.ic1 + self.a3 * v3;
        self.ic1 = 2.0 * v1 - self.ic1;
        self.ic2 = 2.0 * v2 - self.ic2;
        self.m[0] * v0 + self.m[1] * v1 + self.m[2] * v2
    }
    fn flush(&mut self) {
        self.ic1 = flush(self.ic1);
        self.ic2 = flush(self.ic2);
    }
    fn reset(&mut self) {
        self.ic1 = 0.0;
        self.ic2 = 0.0;
    }
}

/// The filter's g for a frequency, kept below Nyquist
fn g_of(f: f32, sr: f32) -> f32 {
    (PI * f.clamp(10.0, sr * 0.45) / sr).tan()
}

fn lowpass(f: f32, k: f32, sr: f32) -> (f32, f32, [f32; 3]) {
    (g_of(f, sr), k, [0.0, 0.0, 1.0])
}

// ---- EQ: Low (a shelf at 150 Hz), Mid (a bell at Focus: 200 Hz – 5 kHz), High (a shelf at 5 kHz), each ±12 dB

const EQ_DB: f32 = 24.0;
const EQ_LOW_HZ: f32 = 150.0;
const EQ_HIGH_HZ: f32 = 5000.0;

pub struct Eq {
    sr: f32,
    bands: [[Core; 3]; 2],
    /// All three flat: the sound passes untouched
    flat: bool,
}

impl Eq {
    pub fn new(sr: f32) -> Self {
        Eq { sr, bands: [[Core::default(); 3]; 2], flat: true }
    }
}

impl Effect for Eq {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        let gain = |v: f32| 10f32.powf((v - 0.5) * EQ_DB / 40.0);
        let (lo, mid, hi) = (gain(k[0]), gain(k[1]), gain(k[3]));
        let q = std::f32::consts::FRAC_1_SQRT_2;
        let kq = 1.0 / q;
        let sr = self.sr;
        let low = (g_of(EQ_LOW_HZ, sr) / lo.sqrt(), kq, [1.0, kq * (lo - 1.0), lo * lo - 1.0]);
        let km = 1.0 / (0.9 * mid);
        let bell = (g_of(exp_map(k[2], 200.0, 5000.0), sr), km, [1.0, km * (mid * mid - 1.0), 0.0]);
        let high = (g_of(EQ_HIGH_HZ, sr) * hi.sqrt(), kq, [hi * hi, kq * (1.0 - hi) * hi, 1.0 - hi * hi]);
        for side in self.bands.iter_mut() {
            for (c, (g, k, m)) in side.iter_mut().zip([low, bell, high]) {
                c.coefs(g, k, m);
            }
        }
        self.flat = [k[0], k[1], k[3]].iter().all(|v| (v - 0.5).abs() < 1e-4);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        if self.flat {
            return;
        }
        for (side, buf) in self.bands.iter_mut().zip([l, r]) {
            for x in buf.iter_mut() {
                *x = side.iter_mut().fold(*x, |v, c| c.tick(v));
            }
            side.iter_mut().for_each(Core::flush);
        }
    }
    fn clear(&mut self) {
        self.bands.iter_mut().flatten().for_each(Core::reset);
    }
}

// ---- Filter: Cutoff 40 Hz – 20 kHz, Resonance, Type from low- through band- to high-pass, and Motion (an LFO on the
// cutoff, up to 4 octaves either way) at Speed (0.05–8 Hz)

pub struct Filter {
    sr: f32,
    cores: [Core; 2],
    cutoff: f32,
    k: f32,
    mix: [f32; 3],
    motion: f32,
    rate: f32,
    phase: f32,
}

impl Filter {
    pub fn new(sr: f32) -> Self {
        Filter { sr, cores: [Core::default(); 2], cutoff: 1000.0, k: 2.0, mix: [0.0, 0.0, 1.0], motion: 0.0, rate: 1.0, phase: 0.0 }
    }
}

impl Effect for Filter {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        self.cutoff = exp_map(k[0], 40.0, 20000.0);
        self.k = 2.0 - 1.9 * k[1].clamp(0.0, 1.0);
        // Low, band and high weights: each type in turn, crossfaded between neighbours
        let t = k[2].clamp(0.0, 1.0);
        let (lw, bw, hw) = ((1.0 - 2.0 * t).max(0.0), 1.0 - (2.0 * t - 1.0).abs(), (2.0 * t - 1.0).max(0.0));
        // high = in − k·band − low; the band-pass a little louder, as it passes only a slice
        self.mix = [hw, -self.k * hw + 1.5 * bw, lw - hw];
        self.motion = 4.0 * k[3].clamp(0.0, 1.0);
        self.rate = exp_map(k[4], 0.05, 8.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        // The LFO moves the cutoff once a block (under a millisecond): far faster than it sweeps
        let n = l.len();
        self.phase = (self.phase + self.rate * n as f32 / self.sr).fract();
        let f = self.cutoff * 2f32.powf(self.motion * (2.0 * PI * self.phase).sin());
        let g = g_of(f, self.sr);
        for (c, buf) in self.cores.iter_mut().zip([l, r]) {
            c.coefs(g, self.k, self.mix);
            for x in buf.iter_mut() {
                *x = c.tick(*x);
            }
            c.flush();
        }
    }
    fn clear(&mut self) {
        self.cores.iter_mut().for_each(Core::reset);
    }
    fn skip(&mut self, n: usize) {
        self.phase = (self.phase + self.rate * n as f32 / self.sr).fract();
    }
}

// ---- Drive: from warm saturation through hard clipping to fuzz (Character), up to +36 dB into it, its level kept
// about the same, a low-pass after it (Tone: 1.2–20 kHz), and Mix with the clean sound

#[inline]
fn shape(x: f32, character: f32) -> f32 {
    let warm = x.tanh();
    let hard = x.clamp(-1.0, 1.0);
    // Fuzz: one side clipped harder than the other, as a transistor does, which adds the even harmonics
    let fuzz = if x > 0.0 { 1.0 - (-x).exp() } else { -0.7 * (1.0 - (x * 1.6).exp()) };
    let c = character.clamp(0.0, 1.0) * 2.0;
    if c < 1.0 {
        warm + (hard - warm) * c
    } else {
        hard + (fuzz - hard) * (c - 1.0)
    }
}

pub struct Drive {
    sr: f32,
    pre: Ramp,
    pre_to: f32,
    comp: Ramp,
    comp_to: f32,
    mix: Ramp,
    mix_to: f32,
    character: f32,
    tone: [Core; 2],
    /// A DC blocker after the fuzz's lopsided curve
    dc: [(f32, f32); 2],
    dc_coef: f32,
}

impl Drive {
    pub fn new(sr: f32) -> Self {
        Drive {
            sr,
            pre: Ramp::at(1.0),
            pre_to: 1.0,
            comp: Ramp::at(1.0),
            comp_to: 1.0,
            mix: Ramp::at(1.0),
            mix_to: 1.0,
            character: 0.0,
            tone: [Core::default(); 2],
            dc: [(0.0, 0.0); 2],
            dc_coef: 1.0 - 2.0 * PI * 10.0 / sr,
        }
    }
}

impl Effect for Drive {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        self.pre_to = 10f32.powf(36.0 * k[0].clamp(0.0, 1.0) / 20.0);
        self.character = k[2];
        // A sound at 0.3 comes out at about 0.3 however hard it is driven
        self.comp_to = 0.3 / shape(self.pre_to * 0.3, k[2]).abs().max(0.05);
        self.mix_to = k[3].clamp(0.0, 1.0);
        let (g, kk, m) = lowpass(exp_map(k[1], 1200.0, 20000.0), 1.4, self.sr);
        self.tone.iter_mut().for_each(|c| c.coefs(g, kk, m));
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        let mut pre = [0f32; BLOCK];
        let mut comp = [0f32; BLOCK];
        let mut mix = [0f32; BLOCK];
        self.pre.begin(self.pre_to, n);
        self.comp.begin(self.comp_to, n);
        self.mix.begin(self.mix_to, n);
        for i in 0..n {
            pre[i] = self.pre.next();
            comp[i] = self.comp.next();
            mix[i] = self.mix.next();
        }
        self.pre.end();
        self.comp.end();
        self.mix.end();
        let c = self.character;
        let a = self.dc_coef;
        for ((tone, dc), buf) in self.tone.iter_mut().zip(self.dc.iter_mut()).zip([l, r]) {
            for (i, x) in buf.iter_mut().enumerate() {
                let y = shape(*x * pre[i], c) * comp[i];
                // One-pole high-pass: y − previous y + a · previous out
                let out = y - dc.0 + a * dc.1;
                dc.0 = y;
                dc.1 = flush(out);
                let wet = tone.tick(out);
                *x += (wet - *x) * mix[i];
            }
            tone.flush();
        }
    }
    fn clear(&mut self) {
        self.tone.iter_mut().for_each(Core::reset);
        self.dc = [(0.0, 0.0); 2];
    }
}

// ---- Bitcrusher: Crush from 16 bits to 2, Downsample from the full rate to a 40th of it (each sample held), Mix

pub struct Bitcrusher {
    levels: f32,
    hold: f32,
    mix: Ramp,
    mix_to: f32,
    count: f32,
    held: [f32; 2],
}

impl Bitcrusher {
    pub fn new(_sr: f32) -> Self {
        Bitcrusher { levels: 32768.0, hold: 1.0, mix: Ramp::at(1.0), mix_to: 1.0, count: 0.0, held: [0.0; 2] }
    }
}

impl Effect for Bitcrusher {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        let bits = 16.0 - 14.0 * k[0].clamp(0.0, 1.0);
        self.levels = 2f32.powf(bits - 1.0);
        let d = k[1].clamp(0.0, 1.0);
        self.hold = 1.0 + 39.0 * d * d;
        self.mix_to = k[2].clamp(0.0, 1.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.mix.begin(self.mix_to, n);
        let q = self.levels;
        for i in 0..n {
            // A new sample is taken once `hold` samples have passed; the rest repeat it
            self.count += 1.0;
            if self.count >= self.hold {
                self.count -= self.hold;
                // Rounded to the nearest level, so silence stays silent (0 is a level)
                self.held = [(l[i] * q).round() / q, (r[i] * q).round() / q];
            }
            let m = self.mix.next();
            l[i] += (self.held[0] - l[i]) * m;
            r[i] += (self.held[1] - r[i]) * m;
        }
        self.mix.end();
    }
    fn clear(&mut self) {
        self.held = [0.0; 2];
        self.count = 0.0;
    }
    fn skip(&mut self, n: usize) {
        // Its samples taken on the same beat as if it had run (silence holds 0)
        for _ in 0..n {
            self.count += 1.0;
            if self.count >= self.hold {
                self.count -= self.hold;
                self.held = [0.0; 2];
            }
        }
    }
}

// ---- Compressor: Amount (threshold 0 to −36 dB and ratio 1:1 to 8:1 together, the level made up by half what it
// takes off at the threshold), Punch (a slower attack lets each hit's start through: 0.3–40 ms), Release (30–800 ms),
// Mix with the uncompressed sound (parallel compression). Both sides take the same gain, so the picture stays put.

pub struct Compressor {
    sr: f32,
    threshold: f32,
    slope: f32,
    makeup: f32,
    attack: f32,
    release: f32,
    mix: Ramp,
    mix_to: f32,
    /// The gain taken off now, in dB (≤ 0)
    gr: f32,
}

/// The knee's width in dB: the ratio comes in gradually around the threshold
const KNEE: f32 = 6.0;

impl Compressor {
    pub fn new(sr: f32) -> Self {
        Compressor {
            sr,
            threshold: 0.0,
            slope: 0.0,
            makeup: 0.0,
            attack: 0.0,
            release: 0.0,
            mix: Ramp::at(1.0),
            mix_to: 1.0,
            gr: 0.0,
        }
    }
    /// The gain change, in dB, for a level in dB
    #[inline]
    fn curve(&self, db: f32) -> f32 {
        let over = db - self.threshold;
        if over <= -KNEE / 2.0 {
            0.0
        } else if over >= KNEE / 2.0 {
            -over * self.slope
        } else {
            let x = over + KNEE / 2.0;
            -self.slope * x * x / (2.0 * KNEE)
        }
    }
}

impl Effect for Compressor {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        let a = k[0].clamp(0.0, 1.0);
        self.threshold = -36.0 * a;
        let ratio = 1.0 + 7.0 * a;
        self.slope = 1.0 - 1.0 / ratio;
        self.makeup = -self.threshold * self.slope * 0.5;
        let coef = |ms: f32| (-1.0 / (ms * 0.001 * self.sr)).exp();
        let p = k[1].clamp(0.0, 1.0);
        let rel = k[2].clamp(0.0, 1.0);
        self.attack = coef(0.3 + 40.0 * p * p);
        self.release = coef(30.0 + 770.0 * rel * rel);
        self.mix_to = k[3].clamp(0.0, 1.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.mix.begin(self.mix_to, n);
        for i in 0..n {
            let peak = l[i].abs().max(r[i].abs()).max(1e-6);
            let want = self.curve(20.0 * peak.log10());
            // Towards more reduction at the attack's pace, back at the release's
            let c = if want < self.gr { self.attack } else { self.release };
            self.gr = flush(want + (self.gr - want) * c);
            let g = 10f32.powf((self.gr + self.makeup) / 20.0);
            let m = self.mix.next();
            l[i] += (l[i] * g - l[i]) * m;
            r[i] += (r[i] * g - r[i]) * m;
        }
        self.mix.end();
    }
    fn clear(&mut self) {
        self.gr = 0.0;
    }
    fn skip(&mut self, n: usize) {
        // Released as on silence (no reduction wanted), a sample at a time as process() does
        for _ in 0..n {
            self.gr = flush(self.gr * self.release);
        }
    }
}
