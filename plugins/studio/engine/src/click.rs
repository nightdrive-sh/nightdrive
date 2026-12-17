// The metronome's click (#5300): a short sine blip on each beat while the song plays, the bar's first beat higher and
// louder. Its own sound, not a track's, mixed dry after the effects so no reverb smears the beat; only the live engine
// turns it on (Cmd::Metronome), so an export never has it. Nothing here allocates: it runs on the audio thread.

/// The bar's first beat and the others, as most DAWs pitch them: a fifth apart, so the two are told apart at once
const ACCENT_HZ: f32 = 1500.0;
const BEAT_HZ: f32 = 1000.0;
const ACCENT_GAIN: f32 = 1.0;
const BEAT_GAIN: f32 = 0.6;
/// How long a click sounds, and how fast it fades (an exponential decay to under -55 dB by its end)
const LENGTH_SECS: f32 = 0.04;
const DECAY_SECS: f32 = 0.006;
/// A millisecond's fade in, so its start doesn't crackle
const ATTACK_SECS: f32 = 0.001;
/// The click at volume 1: loud enough over a full mix, under the limiter's knee
pub const LEVEL: f32 = 0.5;

pub struct Click {
    sr: f32,
    /// Samples until the next click starts (it may start inside a block), None when none is waiting
    wait: Option<usize>,
    next_accent: bool,
    /// The click sounding: samples into it, its pitch and gain
    pos: usize,
    len: usize,
    hz: f32,
    gain: f32,
}

impl Click {
    pub fn new(sr: f32) -> Self {
        Click { sr, wait: None, next_accent: false, pos: 0, len: 0, hz: BEAT_HZ, gain: 0.0 }
    }

    /// A click `delay` samples from now (the beat falls inside the block about to be rendered)
    pub fn trigger(&mut self, delay: usize, accent: bool) {
        self.wait = Some(delay);
        self.next_accent = accent;
    }

    /// Stops what sounds: on Stop, so a click doesn't ring on after the song
    pub fn silence(&mut self) {
        self.wait = None;
        self.len = 0;
    }

    /// A click waits or rings: a count-in's last one plays out after the count (#5378)
    pub fn sounding(&self) -> bool {
        self.wait.is_some() || self.pos < self.len
    }

    fn start(&mut self) {
        self.pos = 0;
        self.len = (LENGTH_SECS * self.sr) as usize;
        (self.hz, self.gain) = if self.next_accent { (ACCENT_HZ, ACCENT_GAIN) } else { (BEAT_HZ, BEAT_GAIN) };
    }

    /// Adds the click to the block at `volume` (0–1)
    pub fn render(&mut self, l: &mut [f32], r: &mut [f32], volume: f32) {
        let attack = ATTACK_SECS * self.sr;
        let decay = DECAY_SECS * self.sr;
        let level = volume.clamp(0.0, 1.0) * LEVEL;
        for i in 0..l.len() {
            if self.wait == Some(0) {
                self.wait = None;
                self.start();
            }
            if let Some(w) = self.wait.as_mut() {
                *w -= 1;
            }
            if self.pos >= self.len {
                continue;
            }
            let t = self.pos as f32;
            let env = (t / attack).min(1.0) * (-t / decay).exp();
            let s = (std::f32::consts::TAU * self.hz * t / self.sr).sin() * env * self.gain * level;
            l[i] += s;
            r[i] += s;
            self.pos += 1;
        }
    }
}
