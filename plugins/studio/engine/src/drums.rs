// Drum machines made of oscillators and noise, in the manner of the 808 and 909: no samples, so they come with every
// install and every hit can be tuned. The keys follow General MIDI's drum map, as the SoundFont kits and a MIDI pad do.
use crate::dsp::{self, Noise, Svf};
use crate::instrument::Instrument;
use crate::pieces::Pieces;

/// The kits a drum track can pick: (id, name). The "gm:" ones are the SoundFont's (sampled.rs).
pub const KITS: &[(&str, &str)] = &[
    ("808", "808"),
    ("909", "909"),
    ("lofi", "Lo-fi"),
    ("gm:0", "Acoustic"),
    ("gm:8", "Room"),
    ("gm:16", "Power"),
    ("gm:24", "Electronic"),
    ("gm:25", "TR-808 (sampled)"),
    ("gm:32", "Jazz"),
    ("gm:40", "Brushes"),
];

/// A "gm:N" kit's program in the SoundFont's drum bank
pub fn sampled_kit(kit: &str) -> Option<u8> {
    kit.strip_prefix("gm:").and_then(|n| n.parse().ok())
}

/// The rows a drum track shows, top to bottom: (key, name)
pub const ROWS: &[(u8, &str)] = &[
    (49, "Crash"),
    (51, "Ride"),
    (46, "Open hat"),
    (42, "Closed hat"),
    (56, "Cowbell"),
    (50, "High tom"),
    (47, "Mid tom"),
    (45, "Low tom"),
    (39, "Clap"),
    (37, "Rim"),
    (38, "Snare"),
    (36, "Kick"),
];

#[derive(Clone, Copy)]
struct Kit {
    kick_hi: f32,
    kick_lo: f32,
    kick_decay: f32,
    kick_bend: f32,
    kick_click: f32,
    snare_hz: f32,
    snare_tone: f32,
    snare_noise: f32,
    hat_closed: f32,
    hat_open: f32,
    metal: f32,
    clap: f32,
    tom_decay: f32,
    /// Lo-fi: hold each sample this many times and keep this many levels
    crush: Option<(usize, f32)>,
}

fn kit(id: &str) -> Kit {
    let k808 = Kit {
        kick_hi: 120.0,
        kick_lo: 48.0,
        kick_decay: 0.9,
        kick_bend: 0.05,
        kick_click: 0.15,
        snare_hz: 185.0,
        snare_tone: 0.18,
        snare_noise: 0.2,
        hat_closed: 0.06,
        hat_open: 0.45,
        metal: 1.0,
        clap: 0.25,
        tom_decay: 0.45,
        crush: None,
    };
    match id {
        "909" => Kit {
            kick_hi: 260.0,
            kick_lo: 52.0,
            kick_decay: 0.45,
            kick_bend: 0.025,
            kick_click: 0.6,
            snare_hz: 200.0,
            snare_tone: 0.1,
            snare_noise: 0.28,
            hat_closed: 0.045,
            hat_open: 0.35,
            metal: 1.35,
            clap: 0.3,
            tom_decay: 0.3,
            crush: None,
        },
        "lofi" => Kit { kick_decay: 0.5, snare_noise: 0.15, hat_open: 0.25, crush: Some((3, 24.0)), ..k808 },
        _ => k808,
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Hit {
    Kick,
    Snare,
    Rim,
    Clap,
    Hat { open: bool },
    Cymbal { ride: bool },
    Tom(f32),
    Cowbell,
}

fn hit_of(key: u8) -> Option<Hit> {
    Some(match key {
        35 | 36 => Hit::Kick,
        38 | 40 => Hit::Snare,
        37 => Hit::Rim,
        39 => Hit::Clap,
        42 | 44 => Hit::Hat { open: false },
        46 => Hit::Hat { open: true },
        49 | 52 | 55 | 57 => Hit::Cymbal { ride: false },
        51 | 53 | 59 => Hit::Cymbal { ride: true },
        41 | 43 => Hit::Tom(90.0),
        45 => Hit::Tom(110.0),
        47 | 48 => Hit::Tom(150.0),
        50 => Hit::Tom(200.0),
        56 => Hit::Cowbell,
        _ => return None,
    })
}

/// The row a key's note is kept in (#5379): every key the kits play sounds as one of the rows' pieces, so a note
/// recorded on another (a pad's 43, which plays a low tom) is stored as that row's key, where it can be seen, picked and
/// deleted. A tom goes to the row whose tom is nearest in pitch. None: a key no kit plays, which isn't recorded.
pub fn row_key(key: u8) -> Option<u8> {
    let hit = hit_of(key)?;
    let off = |row: Hit| match (row, hit) {
        (Hit::Tom(a), Hit::Tom(b)) => Some((a - b).abs()),
        (a, b) if a == b => Some(0.0),
        _ => None,
    };
    ROWS.iter()
        .filter_map(|&(k, _)| Some((k, off(hit_of(k)?)?)))
        .min_by(|a, b| a.1.total_cmp(&b.1))
        .map(|(k, _)| k)
}

/// The six square waves of the 808's cymbals and hats, at ratios that never line up into a pitch
const METAL: [f32; 6] = [205.3, 304.4, 369.6, 522.7, 540.0, 800.0];

#[derive(Clone, Copy)]
struct Voice {
    hit: Hit,
    /// The key it was struck with: its piece's level and place (#5431)
    key: u8,
    on: bool,
    t: usize,
    gain: f32,
    phase: [f32; 6],
    amp: f32,
    amp_coef: f32,
    amp2: f32,
    amp2_coef: f32,
    bend: f32,
    bend_coef: f32,
    f1: Svf,
    f2: Svf,
}

pub struct DrumMachine {
    sr: f32,
    kit: Kit,
    voices: Vec<Voice>,
    noise: Noise,
    next: usize,
    /// Lo-fi's sample-and-hold: samples left to hold, and the levels held (left, right)
    held: (usize, [f32; 2]),
    /// Each key's left and right gain (#5431): where the pieces put them, and where the last block left them, so a
    /// knob's step glides over a block rather than clicking on a ringing cymbal
    sides: [[f32; 2]; 128],
    was: [[f32; 2]; 128],
    /// Every piece as the kit has it and still: the sound is summed as before them, to the bit
    plain: bool,
}

const VOICES: usize = 24;

impl DrumMachine {
    pub fn new(id: &str, sr: f32) -> Self {
        let v = Voice {
            hit: Hit::Kick,
            key: 36,
            on: false,
            t: 0,
            gain: 0.0,
            phase: [0.0; 6],
            amp: 0.0,
            amp_coef: 0.0,
            amp2: 0.0,
            amp2_coef: 0.0,
            bend: 0.0,
            bend_coef: 0.0,
            f1: Svf::default(),
            f2: Svf::default(),
        };
        DrumMachine {
            sr,
            kit: kit(id),
            voices: vec![v; VOICES],
            noise: Noise::new(0x9e37),
            next: 0,
            held: (0, [0.0; 2]),
            sides: [[1.0; 2]; 128],
            was: [[1.0; 2]; 128],
            plain: true,
        }
    }

    fn tick(v: &mut Voice, k: &Kit, sr: f32, noise: &mut Noise) -> f32 {
        let n = noise.next();
        let t = v.t as f32 / sr;
        v.t += 1;
        let out = match v.hit {
            Hit::Kick => {
                let hz = k.kick_lo + (k.kick_hi - k.kick_lo) * v.bend;
                v.phase[0] = (v.phase[0] + hz / sr).fract();
                let click = if t < 0.004 { v.f1.tick(n).high * k.kick_click } else { 0.0 };
                ((dsp::sine(v.phase[0]) * 1.4).tanh() + click) * v.amp
            }
            Hit::Snare => {
                v.phase[0] = (v.phase[0] + k.snare_hz / sr).fract();
                v.phase[1] = (v.phase[1] + k.snare_hz * 1.62 / sr).fract();
                let tone = (dsp::sine(v.phase[0]) + 0.5 * dsp::sine(v.phase[1])) * v.amp2 * 0.6;
                tone + v.f1.tick(n).high * v.amp * 0.8
            }
            Hit::Rim => {
                v.phase[0] = (v.phase[0] + 1700.0 / sr).fract();
                (dsp::sine(v.phase[0]) * 0.5 + v.f1.tick(n).band * 2.0) * v.amp
            }
            Hit::Clap => {
                // Three quick slaps, then the room's tail
                let burst = if t < 0.03 { (-(t % 0.01) / 0.002).exp() } else { 0.0 };
                v.f1.tick(n).band * 3.0 * (burst + v.amp * 0.7)
            }
            Hit::Hat { .. } | Hit::Cymbal { .. } => {
                let mut s = 0.0;
                for (i, f) in METAL.iter().enumerate() {
                    v.phase[i] = (v.phase[i] + f * k.metal / sr).fract();
                    s += if v.phase[i] < 0.5 { 1.0 } else { -1.0 };
                }
                let wash = if matches!(v.hit, Hit::Cymbal { .. }) { n * 2.0 } else { 0.0 };
                v.f2.tick(v.f1.tick(s * 0.25 + wash).band).high * v.amp * 1.6
            }
            Hit::Tom(hz) => {
                let hz = hz * (1.0 + 0.6 * v.bend);
                v.phase[0] = (v.phase[0] + hz / sr).fract();
                (dsp::sine(v.phase[0]) + n * 0.05) * v.amp
            }
            Hit::Cowbell => {
                v.phase[0] = (v.phase[0] + 540.0 / sr).fract();
                v.phase[1] = (v.phase[1] + 800.0 / sr).fract();
                let sq = |p: f32| if p < 0.5 { 1.0 } else { -1.0 };
                v.f1.tick((sq(v.phase[0]) + sq(v.phase[1])) * 0.3).band * v.amp * 1.5
            }
        };
        v.amp *= v.amp_coef;
        v.amp2 *= v.amp2_coef;
        v.bend *= v.bend_coef;
        if v.amp < 1e-4 && v.amp2 < 1e-4 {
            v.on = false;
        }
        out * v.gain
    }
}

impl Instrument for DrumMachine {
    fn note_on(&mut self, key: u8, vel: u8) {
        let Some(hit) = hit_of(key) else { return };
        let (k, sr) = (self.kit, self.sr);
        // A closed hat chokes an open one, as on the machines
        if hit == (Hit::Hat { open: false }) {
            for v in self.voices.iter_mut().filter(|v| v.on && v.hit == Hit::Hat { open: true }) {
                v.amp_coef = dsp::fall_coef(0.02, sr);
            }
        }
        let i = self.voices.iter().position(|v| !v.on).unwrap_or_else(|| {
            self.next = (self.next + 1) % VOICES;
            self.next
        });
        let c = |secs: f32| dsp::fall_coef(secs, sr);
        let mut v = self.voices[i];
        v.hit = hit;
        v.key = key & 127;
        v.on = true;
        v.t = 0;
        v.gain = (vel as f32 / 127.0).powf(1.3);
        v.phase = [0.0, 0.1, 0.27, 0.43, 0.61, 0.8];
        v.amp = 1.0;
        v.amp2 = 0.0;
        v.amp2_coef = 0.0;
        v.bend = 1.0;
        v.bend_coef = c(0.5);
        v.f1.reset();
        v.f2.reset();
        match hit {
            Hit::Kick => {
                v.amp_coef = c(k.kick_decay);
                v.bend_coef = c(k.kick_bend * 6.9);
                v.f1.set(3000.0, 1.4, sr);
            }
            Hit::Snare => {
                v.amp_coef = c(k.snare_noise);
                v.amp2 = 1.0;
                v.amp2_coef = c(k.snare_tone);
                v.f1.set(1800.0, 1.2, sr);
            }
            Hit::Rim => {
                v.amp_coef = c(0.05);
                v.f1.set(2500.0, 0.5, sr);
            }
            Hit::Clap => {
                v.amp_coef = c(k.clap);
                v.f1.set(1200.0, 0.9, sr);
            }
            Hit::Hat { open } => {
                v.amp_coef = c(if open { k.hat_open } else { k.hat_closed });
                v.f1.set(10000.0, 1.0, sr);
                v.f2.set(7000.0, 1.4, sr);
                v.gain *= 0.7;
            }
            Hit::Cymbal { ride } => {
                v.amp_coef = c(if ride { 1.0 } else { 1.8 });
                v.f1.set(if ride { 6000.0 } else { 8000.0 }, 0.8, sr);
                v.f2.set(4000.0, 1.4, sr);
                v.gain *= if ride { 0.4 } else { 0.5 };
            }
            Hit::Tom(_) => {
                v.amp_coef = c(k.tom_decay);
                v.bend_coef = c(0.15);
            }
            Hit::Cowbell => {
                v.amp_coef = c(0.35);
                v.f1.set(800.0, 0.8, sr);
                v.gain *= 0.6;
            }
        }
        self.voices[i] = v;
    }

    fn note_off(&mut self, _key: u8) {}

    fn all_off(&mut self, hard: bool) {
        for v in self.voices.iter_mut() {
            if hard {
                v.on = false;
            } else {
                v.amp_coef = v.amp_coef.min(dsp::fall_coef(0.05, self.sr));
            }
        }
    }

    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        let (k, sr) = (self.kit, self.sr);
        let n = l.len().max(1) as f32;
        let plain = self.plain && self.was == self.sides;
        for i in 0..l.len() {
            let (mut sl, mut sr_) = (0.0, 0.0);
            // How far through the block: a piece's gains go from where they were to where they are set
            let t = (i + 1) as f32 / n;
            for v in self.voices.iter_mut().filter(|v| v.on) {
                let s = Self::tick(v, &k, sr, &mut self.noise);
                if plain {
                    sl += s;
                    sr_ += s;
                } else {
                    let (a, b) = (self.was[v.key as usize], self.sides[v.key as usize]);
                    sl += s * (a[0] + (b[0] - a[0]) * t);
                    sr_ += s * (a[1] + (b[1] - a[1]) * t);
                }
            }
            if let Some((hold, levels)) = k.crush {
                let (count, held) = &mut self.held;
                if *count == 0 {
                    *held = [(sl * levels).round() / levels, (sr_ * levels).round() / levels];
                }
                *count = (*count + 1) % hold;
                [sl, sr_] = *held;
            }
            l[i] = sl * 0.4;
            r[i] = sr_ * 0.4;
        }
        self.was = self.sides;
    }

    fn set_pieces(&mut self, p: &Pieces) {
        // A key not ringing goes to its new place at once: only a ringing one needs the glide
        let ringing = self.voices.iter().filter(|v| v.on).fold(0u128, |m, v| m | 1 << v.key);
        for (key, s) in self.sides.iter_mut().enumerate() {
            *s = p.sides(key as u8);
            if ringing & (1 << key) == 0 {
                self.was[key] = *s;
            }
        }
        self.plain = p.flat();
    }
}

#[cfg(test)]
mod row_key_tests {
    use super::*;

    #[test]
    fn every_key_a_kit_plays_has_a_row_and_a_row_its_own() {
        for key in 0..128u8 {
            match (hit_of(key), row_key(key)) {
                (None, r) => assert_eq!(r, None, "key {key} plays nothing"),
                (Some(_), None) => panic!("key {key} plays but has no row"),
                (Some(_), Some(r)) => assert!(ROWS.iter().any(|&(k, _)| k == r), "key {key} → {r}, not a row"),
            }
        }
        for &(k, _) in ROWS {
            assert_eq!(row_key(k), Some(k), "a row's key is its own");
        }
        // Song 3's pad (#5379): 43 and 41 play a low tom, 48 the mid tom's, 40 a snare, 44 the closed hat
        assert_eq!(row_key(43), Some(45));
        assert_eq!(row_key(41), Some(45));
        assert_eq!(row_key(48), Some(47));
        assert_eq!(row_key(40), Some(38));
        assert_eq!(row_key(44), Some(42));
        assert_eq!(row_key(35), Some(36));
        assert_eq!(row_key(60), None);
    }
}
