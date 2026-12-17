// A track's own Delay and Reverb (#5299), with more to set than the song's shared ones (fx.rs) that every track sends
// to: Delay's Time in the tempo's note values, Feedback, Tone, Spread (ping-pong) and Mix; Reverb's Size, Decay, Tone
// and Mix. Their units are in app/effects.js SHOW too.
use crate::dsp::Svf;
use crate::fx_kinds::{exp_map, flush, Effect, Knobs, Ramp};
use crate::fx_mod::ModLine;

/// Dry and wet gains for a Mix knob: the dry sound stays whole up to the middle, the effect comes up to full by it,
/// so 0.3 is the sound with its echo or room under it and 1 is only the effect
#[inline]
fn dry_wet(mix: f32) -> (f32, f32) {
    let m = mix.clamp(0.0, 1.0);
    ((2.0 * (1.0 - m)).min(1.0), (2.0 * m).min(1.0))
}

// ---- Delay

/// The note values Time steps through, in beats (app/effects.js DELAY_STEPS, with their names)
pub const DELAY_STEPS: [f32; 11] = [0.25, 1.0 / 3.0, 0.375, 0.5, 2.0 / 3.0, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0];
/// The longest echo: a bar of 4/4 at 40 BPM. Slower songs have their longest steps shortened to it
const DELAY_MAX_SECS: f32 = 6.0;
/// How fast a new Time is reached: a short tape-like slide rather than a jump, which would click
const DELAY_SLIDE_SECS: f32 = 0.06;

fn delay_secs(k: &Knobs, tempo: f64) -> f32 {
    let i = (k[0].clamp(0.0, 1.0) * (DELAY_STEPS.len() - 1) as f32).round() as usize;
    (DELAY_STEPS[i] * 60.0 / tempo.clamp(20.0, 400.0) as f32).min(DELAY_MAX_SECS)
}

fn delay_feedback(k: &Knobs) -> f32 {
    0.9 * k[1].clamp(0.0, 1.0)
}

/// Until the echoes are 60 dB down, at most 12 s
pub fn delay_tail(k: &Knobs, tempo: f64) -> f64 {
    let secs = delay_secs(k, tempo) as f64;
    let fb = delay_feedback(k) as f64;
    let repeats = if fb > 0.001 { (0.001f64.ln() / fb.ln()).max(1.0) } else { 1.0 };
    (secs * repeats).min(12.0)
}

/// Until the echoes are 100 dB down (fx_kinds::quiet_secs). Not capped as delay_tail is: a chain skipped before then
/// would cut loud echoes off and play the ones left in its line out of time later. At most ~11 minutes (6 s, fb 0.9).
pub fn delay_quiet(k: &Knobs, tempo: f64) -> f64 {
    let fb = delay_feedback(k) as f64;
    let repeats = if fb > 0.001 { (1e-5f64.ln() / fb.ln()).max(1.0) } else { 1.0 };
    delay_secs(k, tempo) as f64 * (repeats + 1.0)
}

pub struct TrackDelay {
    sr: f32,
    lines: [ModLine; 2],
    /// The echo's length in samples now, sliding to `len_to`
    len: f32,
    len_to: f32,
    slide: f32,
    feedback: Ramp,
    feedback_to: f32,
    spread: f32,
    tone: [Svf; 2],
    dry: Ramp,
    wet: Ramp,
    mix_to: f32,
    fresh: bool,
}

impl TrackDelay {
    pub fn new(sr: f32) -> Self {
        let max = (DELAY_MAX_SECS * sr) as usize + 8;
        TrackDelay {
            sr,
            lines: [ModLine::new(max), ModLine::new(max)],
            len: 1.0,
            len_to: 1.0,
            slide: 1.0 - (-1.0 / (DELAY_SLIDE_SECS * sr)).exp(),
            feedback: Ramp::at(0.0),
            feedback_to: 0.0,
            spread: 0.0,
            tone: [Svf::default(); 2],
            dry: Ramp::at(1.0),
            wet: Ramp::at(0.0),
            mix_to: 0.0,
            fresh: true,
        }
    }
}

impl Effect for TrackDelay {
    fn set(&mut self, k: &Knobs, tempo: f64) {
        self.len_to = delay_secs(k, tempo) * self.sr;
        self.feedback_to = delay_feedback(k);
        let cutoff = exp_map(k[2], 800.0, 18000.0);
        self.tone.iter_mut().for_each(|f| f.set(cutoff, 1.4, self.sr));
        self.spread = k[3].clamp(0.0, 1.0);
        self.mix_to = k[4];
        // Built at its setting, not sliding there from nothing
        if self.fresh {
            self.len = self.len_to;
            let (d, w) = dry_wet(k[4]);
            self.dry = Ramp::at(d);
            self.wet = Ramp::at(w);
            self.feedback = Ramp::at(self.feedback_to);
            self.fresh = false;
        }
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        let (d, w) = dry_wet(self.mix_to);
        self.dry.begin(d, n);
        self.wet.begin(w, n);
        self.feedback.begin(self.feedback_to, n);
        let s = self.spread;
        for i in 0..n {
            self.len += (self.len_to - self.len) * self.slide;
            let (yl, yr) = (self.lines[0].read(self.len), self.lines[1].read(self.len));
            let (yl, yr) = (self.tone[0].tick(yl).low, self.tone[1].tick(yr).low);
            let fb = self.feedback.next();
            // Spread 0: each side echoes itself; 1: the sound goes in on the left and each repeat crosses over
            let mono = 0.5 * (l[i] + r[i]);
            let in_l = l[i] + (mono - l[i]) * s;
            let in_r = r[i] * (1.0 - s);
            self.lines[0].write(in_l + fb * (yl + (yr - yl) * s));
            self.lines[1].write(in_r + fb * (yr + (yl - yr) * s));
            let (dg, wg) = (self.dry.next(), self.wet.next());
            l[i] = l[i] * dg + yl * wg;
            r[i] = r[i] * dg + yr * wg;
        }
        self.dry.end();
        self.wet.end();
        self.feedback.end();
        self.tone.iter_mut().for_each(Svf::flush);
    }
    fn clear(&mut self) {
        self.lines.iter_mut().for_each(ModLine::clear);
        self.tone.iter_mut().for_each(Svf::reset);
    }
}

// ---- Reverb: Freeverb's eight combs and four all-passes a side, as the song's (fx.rs), but its combs read at any
// length, so Size scales the room (0.45–1.35 times Freeverb's), and each comb's feedback is worked out from Decay's
// time (0.3–8 s to 60 dB down), so the decay is what the knob says whatever the size

const COMBS: [f32; 8] = [1116.0, 1188.0, 1277.0, 1356.0, 1422.0, 1491.0, 1557.0, 1617.0];
const ALLPASSES: [usize; 4] = [556, 441, 341, 225];
const SPREAD: f32 = 23.0;
const SIZE_MIN: f32 = 0.45;
const SIZE_MAX: f32 = 1.35;
/// The wet sound's level: Freeverb's combs add up loud, and the more the longer they ring, so what goes in is scaled
/// by the combs' power gain (each 1/(1 − g²)) too, and a long hall isn't far louder than a room
const REVERB_IN: f32 = 0.075;
/// Samples run through one comb before the next (a track's effects get 32 at a time: fx_chain.rs)
const RUN: usize = 64;

fn decay_secs(k: &Knobs) -> f32 {
    let d = k[1].clamp(0.0, 1.0);
    0.3 + 7.7 * d * d
}

pub fn reverb_tail(k: &Knobs) -> f64 {
    decay_secs(k) as f64 + 0.1
}

struct Comb {
    line: ModLine,
    len: f32,
    feedback: f32,
    store: f32,
}

pub struct TrackReverb {
    sr: f32,
    combs: [Vec<Comb>; 2],
    alls: [Vec<(Vec<f32>, usize)>; 2],
    damp: f32,
    /// What goes in is scaled by this (REVERB_IN and the combs' gain)
    input: f32,
    dry: Ramp,
    wet: Ramp,
    mix_to: f32,
    fresh: bool,
}

impl TrackReverb {
    pub fn new(sr: f32) -> Self {
        let scale = sr / 44100.0;
        let side = |extra: f32| {
            let combs = COMBS
                .iter()
                .map(|&n| Comb {
                    line: ModLine::new(((n + extra) * scale * SIZE_MAX) as usize + 4),
                    len: (n + extra) * scale,
                    feedback: 0.8,
                    store: 0.0,
                })
                .collect();
            let alls = ALLPASSES.iter().map(|&n| (vec![0.0; ((n as f32 + extra) * scale) as usize], 0)).collect();
            (combs, alls)
        };
        let (cl, al) = side(0.0);
        let (cr, ar) = side(SPREAD);
        TrackReverb {
            sr,
            combs: [cl, cr],
            alls: [al, ar],
            damp: 0.3,
            input: REVERB_IN * 0.1,
            dry: Ramp::at(1.0),
            wet: Ramp::at(0.0),
            mix_to: 0.0,
            fresh: true,
        }
    }
}

impl Effect for TrackReverb {
    fn set(&mut self, k: &Knobs, _tempo: f64) {
        let size = SIZE_MIN + (SIZE_MAX - SIZE_MIN) * k[0].clamp(0.0, 1.0);
        let t60 = decay_secs(k);
        let scale = self.sr / 44100.0;
        let mut power = 0.0;
        for (side, extra) in self.combs.iter_mut().zip([0.0, SPREAD]) {
            for (c, n) in side.iter_mut().zip(COMBS) {
                c.len = (n + extra) * scale * size;
                // The gain a pass that leaves 60 dB down after t60: 10^(−3·len / (sr·t60))
                c.feedback = 10f32.powf(-3.0 * c.len / (self.sr * t60)).min(0.985);
                power += 1.0 - c.feedback * c.feedback;
            }
        }
        self.input = REVERB_IN * (power / 16.0).sqrt();
        self.damp = 0.05 + 0.6 * (1.0 - k[2].clamp(0.0, 1.0));
        // Built at its setting, not fading in from dry
        if self.fresh {
            let (d, w) = dry_wet(k[3]);
            self.dry = Ramp::at(d);
            self.wet = Ramp::at(w);
            self.fresh = false;
        }
        self.mix_to = k[3];
    }
    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        let (d, w) = dry_wet(self.mix_to);
        self.dry.begin(d, n);
        self.wet.begin(w, n);
        let damp = self.damp;
        // Each comb's distance worked out once a run rather than on every sample, and the eight combs of a side
        // still side by side on each sample, as their chains don't wait on each other (#5317)
        for (l, r) in l.chunks_mut(RUN).zip(r.chunks_mut(RUN)) {
            let m = l.len();
            let mut input = [0f32; RUN];
            for i in 0..m {
                input[i] = (l[i] + r[i]) * 0.5 * self.input;
            }
            let mut out = [[0f32; RUN]; 2];
            for (side, acc) in out.iter_mut().enumerate() {
                let combs = &mut self.combs[side];
                let mut taps = [(0usize, 0f32); COMBS.len()];
                for (t, c) in taps.iter_mut().zip(combs.iter()) {
                    *t = c.line.tap(c.len);
                }
                for i in 0..m {
                    let mut sum = 0.0;
                    for (c, &tap) in combs.iter_mut().zip(taps.iter()) {
                        let y = c.line.read_at(tap);
                        c.store = flush(y * (1.0 - damp) + c.store * damp);
                        c.line.write(input[i] + c.store * c.feedback);
                        sum += y;
                    }
                    acc[i] = sum;
                }
                for (b, j) in self.alls[side].iter_mut() {
                    for a in acc[..m].iter_mut() {
                        let y = b[*j];
                        b[*j] = flush(*a + y * 0.5);
                        *j = crate::fx_mod::wrap(*j + 1, b.len());
                        *a = y - *a;
                    }
                }
            }
            for i in 0..m {
                let (dg, wg) = (self.dry.next(), self.wet.next());
                l[i] = l[i] * dg + out[0][i] * wg;
                r[i] = r[i] * dg + out[1][i] * wg;
            }
        }
        self.dry.end();
        self.wet.end();
    }
    fn clear(&mut self) {
        for c in self.combs.iter_mut().flatten() {
            c.line.clear();
            c.store = 0.0;
        }
        for (b, _) in self.alls.iter_mut().flatten() {
            b.fill(0.0);
        }
    }
}
