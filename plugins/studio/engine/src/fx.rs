// The two shared effects every track sends to (Reverb and Delay), and the master's limiter. One of each for the song,
// as on a mixing desk's aux sends: cheaper than one per track, and the tracks sit in the same room.
use crate::dsp::Svf;
use crate::fx_kinds::flush;
use crate::fx_mod::wrap;
use crate::project::{DelayParams, ReverbParams};

/// Freeverb (Jezar's): eight damped combs into four all-passes per side, the right side's delays a little longer so
/// the two sides differ and the room is wide
pub struct Reverb {
    combs: [Vec<(Vec<f32>, usize, f32)>; 2],
    alls: [Vec<(Vec<f32>, usize)>; 2],
    feedback: f32,
    damp: f32,
}

const COMBS: [usize; 8] = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617];
const ALLPASSES: [usize; 4] = [556, 441, 341, 225];
const STEREO_SPREAD: usize = 23;

impl Reverb {
    pub fn new(sr: f32) -> Self {
        let scale = sr / 44100.0;
        let side = |extra: usize| {
            let combs = COMBS.iter().map(|&n| (vec![0.0; ((n + extra) as f32 * scale) as usize], 0, 0.0)).collect();
            let alls = ALLPASSES.iter().map(|&n| (vec![0.0; ((n + extra) as f32 * scale) as usize], 0)).collect();
            (combs, alls)
        };
        let (cl, al) = side(0);
        let (cr, ar) = side(STEREO_SPREAD);
        let mut r = Reverb { combs: [cl, cr], alls: [al, ar], feedback: 0.0, damp: 0.0 };
        r.set(&ReverbParams::default());
        r
    }
    pub fn set(&mut self, p: &ReverbParams) {
        self.feedback = 0.7 + 0.28 * p.size.clamp(0.0, 1.0);
        self.damp = 0.05 + 0.6 * (1.0 - p.tone.clamp(0.0, 1.0));
    }
    pub fn clear(&mut self) {
        for side in self.combs.iter_mut() {
            for (b, _, s) in side.iter_mut() {
                b.fill(0.0);
                *s = 0.0;
            }
        }
        for side in self.alls.iter_mut() {
            for (b, _) in side.iter_mut() {
                b.fill(0.0);
            }
        }
    }
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let (fb, damp) = (self.feedback, self.damp);
        for (ch, buf) in [l, r].into_iter().enumerate() {
            for x in buf.iter_mut() {
                let input = *x * 0.015;
                let mut out = 0.0;
                for (b, i, store) in self.combs[ch].iter_mut() {
                    let y = b[*i];
                    // Flushed as the track Reverb's: a tail fading out settles into subnormal numbers, which are
                    // slow on many CPUs (x86's), and kept the room busy long after it went quiet
                    *store = flush(y * (1.0 - damp) + *store * damp);
                    b[*i] = input + *store * fb;
                    *i = wrap(*i + 1, b.len());
                    out += y;
                }
                for (b, i) in self.alls[ch].iter_mut() {
                    let y = b[*i];
                    b[*i] = flush(out + y * 0.5);
                    *i = wrap(*i + 1, b.len());
                    out = y - out;
                }
                *x = out;
            }
        }
    }
}

/// A tempo-synced echo, crossing sides on each repeat (ping-pong), its repeats darker each time
pub struct Delay {
    buf: [Vec<f32>; 2],
    pos: usize,
    len: usize,
    feedback: f32,
    tone: [Svf; 2],
    sr: f32,
}

const MAX_DELAY_SECS: f32 = 3.0;

impl Delay {
    pub fn new(sr: f32) -> Self {
        let n = (sr * MAX_DELAY_SECS) as usize;
        Delay { buf: [vec![0.0; n], vec![0.0; n]], pos: 0, len: 1, feedback: 0.0, tone: [Svf::default(); 2], sr }
    }
    pub fn set(&mut self, p: &DelayParams, tempo: f64) {
        let secs = (p.time.max(0.0625) as f64 * 60.0 / tempo.max(20.0)) as f32;
        self.len = ((secs * self.sr) as usize).clamp(1, self.buf[0].len() - 1);
        self.feedback = p.feedback.clamp(0.0, 0.92);
        let cutoff = 800.0 * 2f32.powf(p.tone.clamp(0.0, 1.0) * 4.5);
        for f in self.tone.iter_mut() {
            f.set(cutoff, 1.4, self.sr);
        }
    }
    pub fn clear(&mut self) {
        for b in self.buf.iter_mut() {
            b.fill(0.0);
        }
        // The repeats' filters too: a state that isn't a number would fill the cleared line again (#5295)
        for f in self.tone.iter_mut() {
            f.reset();
        }
    }
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = self.buf[0].len();
        for i in 0..l.len() {
            let read = wrap(self.pos + n - self.len, n);
            let (yl, yr) = (self.buf[0][read], self.buf[1][read]);
            // The input goes in mono on the left; each repeat crosses to the other side
            let mono = (l[i] + r[i]) * 0.5;
            self.buf[0][self.pos] = mono + self.tone[0].tick(yr).low * self.feedback;
            self.buf[1][self.pos] = self.tone[1].tick(yl).low * self.feedback;
            self.pos = wrap(self.pos + 1, n);
            l[i] = yl;
            r[i] = yr;
        }
        // Its repeats' filters, which would otherwise leave subnormal numbers circling for ever (#5299)
        for f in self.tone.iter_mut() {
            f.flush();
        }
    }
}

/// The master's last stage: a gentle saturation that only bends what nears full scale, so a loud song doesn't clip
/// into crackle
#[inline]
pub fn limit(x: f32) -> f32 {
    const KNEE: f32 = 0.8;
    let a = x.abs();
    if a <= KNEE {
        x
    } else {
        let over = (a - KNEE) / (1.0 - KNEE);
        x.signum() * (KNEE + (1.0 - KNEE) * over.tanh())
    }
}
