// What a sampled track's knobs do to its sound (project::SoundParams). rustysynth has no controller for a note's
// attack, release or filter (no CC 72–74, its NRPN does nothing) and its presets can't be changed once read, so:
// - Attack and Release act per note: each note gets a MIDI channel of its own (Envelopes, here), whose Expression
//   (CC 11) sampled.rs turns as the note swells in and fades out, so one note's envelope never moves another's.
// - Brightness, Resonance and Drive act on the track's whole sound after it is rendered (Shaper): a filter and a
//   saturator, as an insert on a mixer would be. The filter follows the highest held note, as a synth's keyboard
//   tracking does, so Dark is dark on any note rather than silent on high ones.
// At their defaults none of it runs, so the instrument sounds exactly as the SoundFont plays it.
use crate::dsp::{key_hz, Svf};
use crate::project::SoundParams;

/// Attack from none to this many seconds, the knob squared so the short ones get most of its turn
const ATTACK_MAX: f32 = 3.0;
/// Release adds up to this many seconds to the instrument's own release
const RELEASE_MAX: f32 = 5.0;
/// A release's fade, as rustysynth makes it: down by e^-9.226 (-80 dB) over its time, the same slope in dB all the way
pub const RELEASE_DEPTH: f32 = 9.226;
/// Brightness 0 puts the cutoff this many times over the highest held note's pitch, so the darkest setting keeps every
/// note's fundamental: a fixed 60 Hz took a lead's notes 25–30 dB down, heard as the sound cut (#5295). 1 is out of the
/// way (20 kHz and the filter off)
const CUTOFF_OVER_NOTE: f32 = 1.5;
const CUTOFF_MAX: f32 = 20000.0;
const CURVE: f32 = 1.6;
/// How far a turned knob's cutoff moves per block of 32: a few milliseconds to get there, so a turn doesn't zip
const CUTOFF_GLIDE: f32 = 0.25;
/// A fade is over below this (-60 dB): the note is let go, to end inaudibly in the instrument's own release
const SILENT: f32 = 0.001;

/// Attack in samples, from its knob
pub fn attack_samples(p: &SoundParams, sr: f32) -> f32 {
    ATTACK_MAX * p.attack.clamp(0.0, 1.0).powi(2) * sr
}
/// The seconds Release adds to the instrument's own
pub fn release_extra(p: &SoundParams) -> f32 {
    RELEASE_MAX * p.release.clamp(0.0, 1.0).powi(2)
}
/// A fade's fall per sample for a release of `own` (the instrument's, in seconds) lengthened by `extra`: the slope
/// the instrument's own release would have, had it been that long. So the fade is never quicker than the
/// instrument's own, and a little Release lengthens it a little
pub fn rate_for_release(own: f32, extra: f32, sr: f32) -> f32 {
    RELEASE_DEPTH / ((own.max(0.0) + extra) * sr).max(1.0)
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Phase {
    /// Free: what sounded on it is below hearing
    Idle,
    /// Its key is down: swelling in (gain < 1) or at full
    Held,
    /// Let go but still held underneath, fading by our Release (slower than the instrument's own would)
    Fading,
    /// Let go and handed to the instrument's own release, its gain then only our reckoning of how loud it still is
    Released,
}

/// One channel's note and where its envelope is
#[derive(Clone, Copy, Debug)]
pub struct Slot {
    pub channel: i32,
    pub phase: Phase,
    pub key: u8,
    pub gain: f32,
    /// How much its gain's log falls per sample: Fading by our Release, Released by the instrument's own
    pub rate: f32,
    /// The instrument's own release for its key, as such a rate
    pub own: f32,
    /// When it last started or was let go: of the free ones, the oldest is taken first
    pub stamp: u64,
}

/// The channels a sampled track plays its notes on when Attack or Release is turned: every melodic one but 0, which
/// plays as before at their defaults, and takes any note past these 14 (rustysynth's channel 10, index 9, is drums)
pub const CHANNELS: [i32; 14] = [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15];
/// A let-go note this quiet (-40 dB) may give its channel to a new note when none is free: what is cut is barely heard
const STEAL: f32 = 0.01;
/// Below this (-80 dB) a released note is gone, and its channel free
const GONE: f32 = 0.0001;

pub struct Envelopes {
    pub slots: [Slot; 14],
    clock: u64,
}

impl Envelopes {
    pub fn new() -> Self {
        let mut slots = [Slot { channel: 0, phase: Phase::Idle, key: 0, gain: 1.0, rate: 0.0, own: 0.0, stamp: 0 }; 14];
        for (s, ch) in slots.iter_mut().zip(CHANNELS) {
            s.channel = ch;
        }
        Envelopes { slots, clock: 0 }
    }

    /// The slot for a new note (`own`: its key's own release, as a rate): a free one, else the quietest let-go one if
    /// it is barely heard. None when every channel holds something that would be heard cut: the note then plays as
    /// recorded on channel 1, rather than cutting another (more than 14 notes at once, or long tails overlapping)
    pub fn take(&mut self, key: u8, attack: f32, own: f32) -> Option<usize> {
        let free =
            (0..self.slots.len()).filter(|&i| self.slots[i].phase == Phase::Idle).min_by_key(|&i| self.slots[i].stamp);
        let quiet = || {
            (0..self.slots.len())
                .filter(|&i| {
                    matches!(self.slots[i].phase, Phase::Fading | Phase::Released) && self.slots[i].gain < STEAL
                })
                .min_by(|&a, &b| self.slots[a].gain.total_cmp(&self.slots[b].gain))
        };
        let i = free.or_else(quiet)?;
        self.clock += 1;
        let s = &mut self.slots[i];
        s.phase = Phase::Held;
        s.key = key;
        s.gain = if attack > 0.0 { 0.0 } else { 1.0 };
        s.own = own;
        s.stamp = self.clock;
        Some(i)
    }

    /// The key let go: the slots it was held on, to fade at `rate` (Release turned: rate_for_release) or to hand to
    /// the instrument's own release (rate 0)
    pub fn let_go(&mut self, key: u8, rate: f32, mut hand_over: impl FnMut(i32)) {
        self.clock += 1;
        for s in self.slots.iter_mut().filter(|s| s.phase == Phase::Held && s.key == key) {
            s.stamp = self.clock;
            if rate > 0.0 {
                s.phase = Phase::Fading;
                s.rate = rate;
            } else {
                s.phase = Phase::Released;
                s.rate = s.own;
                hand_over(s.channel);
            }
        }
    }

    /// Moves each envelope on by n samples. `ended` gets the channel and key of a fade that is over, to be let go
    pub fn advance(&mut self, n: usize, attack: f32, mut ended: impl FnMut(i32, u8)) {
        for s in self.slots.iter_mut() {
            match s.phase {
                Phase::Held if s.gain < 1.0 => {
                    s.gain = if attack > 0.0 { (s.gain + n as f32 / attack).min(1.0) } else { 1.0 };
                }
                Phase::Fading => {
                    // Even in dB, as the instrument's own release: heard as fading evenly all the way down, where a
                    // straight line seems to hang and then drop
                    s.gain *= (-s.rate * n as f32).exp();
                    if s.gain < SILENT {
                        s.phase = Phase::Released;
                        s.rate = s.own;
                        ended(s.channel, s.key);
                    }
                }
                Phase::Released => {
                    s.gain *= (-s.rate * n as f32).exp();
                    if s.gain < GONE {
                        s.phase = Phase::Idle;
                    }
                }
                _ => {}
            }
        }
    }

    /// Everything stopped at once (a hard stop, a new song)
    pub fn clear(&mut self) {
        for s in self.slots.iter_mut() {
            s.phase = Phase::Idle;
            s.gain = 1.0;
        }
    }
}

/// A channel's Expression (CC 11, 14 bits) for an envelope's gain: rustysynth squares volume × expression, so the
/// square root, and full gain is the 127 a channel starts with
pub fn expression(gain: f32) -> i32 {
    ((gain.clamp(0.0, 1.0).sqrt() * (127 << 7) as f32).round() as i32).min(16383)
}

/// Brightness, Resonance and Drive on a track's rendered sound
pub struct Shaper {
    sr: f32,
    filters: [Svf; 2],
    /// The cutoff now, gliding to the knob's
    cutoff: f32,
    /// The filter was running last block: a filter brought back in starts from silence, not from an old state
    filtering: bool,
    /// The note Brightness's darkest cutoff follows: the highest held, or the last one while the tails ring on
    key: u8,
}

impl Shaper {
    pub fn new(sr: f32) -> Self {
        Shaper { sr, filters: [Svf::default(); 2], cutoff: CUTOFF_MAX, filtering: false, key: 60 }
    }

    /// The highest key held now (sampled.rs): the cutoff glides there with the next block
    pub fn follow(&mut self, key: u8) {
        self.key = key.min(127);
    }

    /// The filter's state cleared, as after a hard stop or a sample that wasn't a number (engine.rs)
    pub fn reset(&mut self) {
        self.filters = [Svf::default(); 2];
        self.filtering = false;
        self.cutoff = CUTOFF_MAX;
    }

    /// The cutoff Brightness asks for over the note followed: from just over its pitch to 20 kHz, even in octaves
    pub fn target(&self, bright: f32) -> f32 {
        let low = (CUTOFF_OVER_NOTE * key_hz(self.key as f32)).min(CUTOFF_MAX);
        low * (CUTOFF_MAX / low).powf(bright.clamp(0.0, 1.0).powf(CURVE))
    }

    /// Drive first, then the filter: a darker setting takes the edge off what the drive adds, as on an amp
    pub fn process(&mut self, p: &SoundParams, l: &mut [f32], r: &mut [f32]) {
        let drive = p.drive.clamp(0.0, 1.0);
        if drive > 0.0 {
            // tanh brings the peaks down as it thickens: what it takes is given back in part, so turning it up is
            // heard as dirt more than as loudness
            let k = 1.0 + 24.0 * drive * drive;
            let makeup = k.powf(-0.4);
            for x in l.iter_mut().chain(r.iter_mut()) {
                *x = (*x * k).tanh() * makeup;
            }
        }
        let bright = p.bright.clamp(0.0, 1.0);
        if bright >= 1.0 {
            self.filtering = false;
            self.cutoff = CUTOFF_MAX;
            return;
        }
        let target = self.target(bright);
        if !self.filtering {
            self.filters = [Svf::default(); 2];
            self.filtering = true;
        }
        // Gliding in the log of the cutoff, so a turn sounds even across the range
        self.cutoff *= (target / self.cutoff).powf(CUTOFF_GLIDE);
        // k = 1/Q: √2 is flat (Butterworth), towards 0.2 it rings (+14 dB at the cutoff)
        let k = std::f32::consts::SQRT_2 * (1.0 - p.resonance.clamp(0.0, 1.0)) + 0.2 * p.resonance.clamp(0.0, 1.0);
        for (f, buf) in self.filters.iter_mut().zip([l, r]) {
            f.set(self.cutoff, k, self.sr);
            for x in buf.iter_mut() {
                *x = f.tick(*x).low;
            }
        }
    }
}
