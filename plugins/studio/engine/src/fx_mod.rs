// The track effects that move (#5299): Chorus, Flanger and Phaser, each a slow wave (an LFO) sweeping a short delay or
// a row of all-pass filters, mixed with the sound as it came in. Their knobs' units are in app/effects.js SHOW too.
use crate::fx_kinds::{exp_map, flush, Effect, Knobs, Ramp};
use std::f32::consts::PI;

/// i mod n for an i below 2n, without a division
#[inline]
pub fn wrap(i: usize, n: usize) -> usize {
    if i >= n {
        i - n
    } else {
        i
    }
}

/// A delay line read at any distance, between samples by a straight line
pub struct ModLine {
    buf: Vec<f32>,
    pos: usize,
}

impl ModLine {
    pub fn new(max_samples: usize) -> Self {
        ModLine { buf: vec![0.0; max_samples.max(4) + 2], pos: 0 }
    }
    #[inline]
    pub fn read(&self, samples: f32) -> f32 {
        self.read_at(self.tap(samples))
    }
    /// A distance as read() takes it, worked out once for a read at the same distance on every sample (a comb's)
    #[inline]
    pub fn tap(&self, samples: f32) -> (usize, f32) {
        let d = samples.clamp(1.0, (self.buf.len() - 2) as f32);
        let i = d as usize;
        (i, d - i as f32)
    }
    #[inline]
    pub fn read_at(&self, (i, f): (usize, f32)) -> f32 {
        let n = self.buf.len();
        // pos − i wrapped round the buffer, and the sample before it: i ≤ n − 2, so one subtraction wraps either. A
        // compare instead of `%`: a division a read, three a comb, was most of a reverb's time (#5317)
        let a = wrap(self.pos + n - i, n);
        let b = if a == 0 { n - 1 } else { a - 1 };
        let (a, b) = (self.buf[a], self.buf[b]);
        a + (b - a) * f
    }
    #[inline]
    pub fn write(&mut self, x: f32) {
        self.pos = wrap(self.pos + 1, self.buf.len());
        self.buf[self.pos] = flush(x);
    }
    pub fn clear(&mut self) {
        self.buf.fill(0.0);
    }
}

/// A crossfade between what came in and the effect, 0 all dry, 1 all effect
#[inline]
fn blend(dry: f32, wet: f32, m: f32) -> f32 {
    dry + (wet - dry) * m
}

// ---- Chorus: two voices (left and right) each a copy delayed 12 ms give or take Depth (up to 8 ms), swept at Speed
// (0.1–5 Hz); Width sets the two sweeps apart (0 together, 1 opposite), Mix how much of them is heard

pub struct Chorus {
    sr: f32,
    lines: [ModLine; 2],
    depth: Ramp,
    depth_to: f32,
    rate: f32,
    offset: f32,
    phase: f32,
    mix: Ramp,
    mix_to: f32,
}

const CHORUS_BASE_MS: f32 = 12.0;
const CHORUS_DEPTH_MS: f32 = 8.0;

impl Chorus {
    pub fn new(sr: f32) -> Self {
        let max = ((CHORUS_BASE_MS + CHORUS_DEPTH_MS) * 0.001 * sr) as usize + 8;
        Chorus {
            sr,
            lines: [ModLine::new(max), ModLine::new(max)],
            depth: Ramp::at(0.0),
            depth_to: 0.0,
            rate: 1.0,
            offset: 0.0,
            phase: 0.0,
            mix: Ramp::at(0.5),
            mix_to: 0.5,
        }
    }
}

impl Effect for Chorus {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        self.depth_to = CHORUS_DEPTH_MS * 0.001 * self.sr * k[0].clamp(0.0, 1.0);
        self.rate = exp_map(k[1], 0.1, 5.0) / self.sr;
        self.offset = 0.5 * k[2].clamp(0.0, 1.0);
        self.mix_to = k[3].clamp(0.0, 1.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.depth.begin(self.depth_to, n);
        self.mix.begin(self.mix_to, n);
        let base = CHORUS_BASE_MS * 0.001 * self.sr;
        for i in 0..n {
            let depth = self.depth.next();
            let m = self.mix.next();
            self.phase = (self.phase + self.rate).fract();
            for (side, x) in [&mut l[i], &mut r[i]].into_iter().enumerate() {
                let ph = self.phase + self.offset * side as f32;
                let d = base + depth * 0.5 * (1.0 + (2.0 * PI * ph).sin());
                let line = &mut self.lines[side];
                line.write(*x);
                let wet = line.read(d);
                *x = blend(*x, wet, m);
            }
        }
        self.depth.end();
        self.mix.end();
    }
    fn clear(&mut self) {
        self.lines.iter_mut().for_each(ModLine::clear);
    }
    fn skip(&mut self, n: usize) {
        // A sample at a time, as process() does, so the sweep comes back exactly where it would have been
        for _ in 0..n {
            self.phase = (self.phase + self.rate).fract();
        }
    }
}

// ---- Flanger: a copy 0.3 ms and up to 5.5 ms more behind (Depth), swept at Speed (0.05–4 Hz), fed back into itself
// (Feedback, up to 0.9) for the jet's ring; the right side's sweep a quarter turn on

pub struct Flanger {
    sr: f32,
    lines: [ModLine; 2],
    depth: Ramp,
    depth_to: f32,
    rate: f32,
    phase: f32,
    feedback: Ramp,
    feedback_to: f32,
    last: [f32; 2],
    mix: Ramp,
    mix_to: f32,
}

const FLANGER_MIN_MS: f32 = 0.3;

impl Flanger {
    pub fn new(sr: f32) -> Self {
        let max = (6.0 * 0.001 * sr) as usize + 8;
        Flanger {
            sr,
            lines: [ModLine::new(max), ModLine::new(max)],
            depth: Ramp::at(0.0),
            depth_to: 0.0,
            rate: 1.0,
            phase: 0.0,
            feedback: Ramp::at(0.0),
            feedback_to: 0.0,
            last: [0.0; 2],
            mix: Ramp::at(0.5),
            mix_to: 0.5,
        }
    }
}

impl Effect for Flanger {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        self.depth_to = (0.2 + 5.0 * k[0].clamp(0.0, 1.0)) * 0.001 * self.sr;
        self.rate = exp_map(k[1], 0.05, 4.0) / self.sr;
        self.feedback_to = 0.9 * k[2].clamp(0.0, 1.0);
        self.mix_to = k[3].clamp(0.0, 1.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.depth.begin(self.depth_to, n);
        self.feedback.begin(self.feedback_to, n);
        self.mix.begin(self.mix_to, n);
        let base = FLANGER_MIN_MS * 0.001 * self.sr;
        for i in 0..n {
            let depth = self.depth.next();
            let fb = self.feedback.next();
            let m = self.mix.next();
            self.phase = (self.phase + self.rate).fract();
            for (side, x) in [&mut l[i], &mut r[i]].into_iter().enumerate() {
                let ph = self.phase + 0.25 * side as f32;
                // A triangle, as tape flanging sweeps: evenly up and down
                let tri = 1.0 - 2.0 * (ph.fract() - 0.5).abs();
                let line = &mut self.lines[side];
                line.write(*x + self.last[side] * fb);
                let wet = line.read(base + depth * tri);
                self.last[side] = flush(wet);
                *x = blend(*x, wet, m);
            }
        }
        self.depth.end();
        self.feedback.end();
        self.mix.end();
    }
    fn clear(&mut self) {
        self.lines.iter_mut().for_each(ModLine::clear);
        self.last = [0.0; 2];
    }
    fn skip(&mut self, n: usize) {
        // A sample at a time, as process() does, so the sweep comes back exactly where it would have been
        for _ in 0..n {
            self.phase = (self.phase + self.rate).fract();
        }
    }
}

// ---- Phaser: six all-pass stages swept from 300 Hz up to five octaves above it (Depth) at Speed (0.05–4 Hz), the
// last fed back into the first (Feedback, up to 0.85); mixed with the sound, their notches move through it

const STAGES: usize = 6;
const PHASER_LOW_HZ: f32 = 300.0;

pub struct Phaser {
    sr: f32,
    states: [[f32; STAGES]; 2],
    last: [f32; 2],
    depth: f32,
    rate: f32,
    phase: f32,
    feedback: Ramp,
    feedback_to: f32,
    mix: Ramp,
    mix_to: f32,
}

impl Phaser {
    pub fn new(sr: f32) -> Self {
        Phaser {
            sr,
            states: [[0.0; STAGES]; 2],
            last: [0.0; 2],
            depth: 0.0,
            rate: 1.0,
            phase: 0.0,
            feedback: Ramp::at(0.0),
            feedback_to: 0.0,
            mix: Ramp::at(0.5),
            mix_to: 0.5,
        }
    }
}

impl Effect for Phaser {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        self.depth = 5.0 * k[0].clamp(0.0, 1.0);
        self.rate = exp_map(k[1], 0.05, 4.0);
        self.feedback_to = 0.85 * k[2].clamp(0.0, 1.0);
        self.mix_to = k[3].clamp(0.0, 1.0);
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        // The sweep moves once a block: a slow wave, far slower than a block
        self.phase = (self.phase + self.rate * n as f32 / self.sr).fract();
        self.feedback.begin(self.feedback_to, n);
        self.mix.begin(self.mix_to, n);
        let mut coef = [0f32; 2];
        for (side, c) in coef.iter_mut().enumerate() {
            let ph = self.phase + 0.25 * side as f32;
            let lfo = 0.5 * (1.0 + (2.0 * PI * ph).sin());
            let f = (PHASER_LOW_HZ * 2f32.powf(self.depth * lfo)).min(self.sr * 0.45);
            let t = (PI * f / self.sr).tan();
            *c = (t - 1.0) / (t + 1.0);
        }
        for i in 0..n {
            let fb = self.feedback.next();
            let m = self.mix.next();
            for (side, x) in [&mut l[i], &mut r[i]].into_iter().enumerate() {
                let a = coef[side];
                let mut v = *x + self.last[side] * fb;
                for s in self.states[side].iter_mut() {
                    // First-order all-pass: (a + z⁻¹) / (1 + a·z⁻¹)
                    let y = a * v + *s;
                    *s = flush(v - a * y);
                    v = y;
                }
                self.last[side] = flush(v);
                *x = blend(*x, v, m);
            }
        }
        self.feedback.end();
        self.mix.end();
    }
    fn clear(&mut self) {
        self.states = [[0.0; STAGES]; 2];
        self.last = [0.0; 2];
    }
    fn skip(&mut self, n: usize) {
        self.phase = (self.phase + self.rate * n as f32 / self.sr).fract();
    }
}
