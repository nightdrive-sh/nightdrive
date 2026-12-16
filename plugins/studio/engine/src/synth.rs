// Studio's own synth: up to 16 voices, each a stack of detuned oscillators (morphing sine → square) and a sub, through
// drive and a resonant low-pass with its own envelope, an amp envelope and a shared LFO. What its controls mean is
// synth_map.rs's; this file only plays it.
use crate::dsp::{self, Env, Svf};
use crate::instrument::Instrument;
use crate::project::SynthParams;
use crate::synth_map::{self, Mapped, MAX_UNISON};

const VOICES: usize = 16;
const VOICE_GAIN: f32 = 0.4;
/// The filter's cutoff is never under the note's own pitch times this, so the darkest setting keeps its fundamental
const CUTOFF_OVER_NOTE: f32 = 1.0;
/// The filter's coefficients are worked out every this many samples: tan() per sample costs much and nobody hears it
const CONTROL_EVERY: usize = 16;

#[derive(Clone, Copy)]
struct Voice {
    key: u8,
    vel: f32,
    /// The note's pitch in semitones (a float, for glide) and where it glides to
    pitch: f32,
    target: f32,
    phases: [f32; MAX_UNISON],
    sub_phase: f32,
    amp: Env,
    fenv: Env,
    filt_l: Svf,
    filt_r: Svf,
    held: bool,
    age: u64,
    countdown: usize,
}

impl Default for Voice {
    fn default() -> Self {
        Voice {
            key: 0,
            vel: 0.0,
            pitch: 60.0,
            target: 60.0,
            phases: [0.0; MAX_UNISON],
            sub_phase: 0.0,
            amp: Env::default(),
            fenv: Env::default(),
            filt_l: Svf::default(),
            filt_r: Svf::default(),
            held: false,
            age: 0,
            countdown: 0,
        }
    }
}

pub struct Synth {
    sr: f32,
    m: Mapped,
    voices: [Voice; VOICES],
    lfo_phase: f32,
    clock: u64,
    /// Mono: the keys held, newest last, so letting go of one goes back to the one before (as a mono synth does)
    held: Vec<u8>,
}

impl Synth {
    pub fn new(p: &SynthParams, sr: f32) -> Self {
        let mut s = Synth {
            sr,
            m: synth_map::map(p),
            voices: [Voice::default(); VOICES],
            lfo_phase: 0.0,
            clock: 0,
            // Every MIDI key, so holding many never grows it on the audio thread
            held: Vec::with_capacity(128),
        };
        s.apply_envs();
        s
    }

    fn apply_envs(&mut self) {
        let m = self.m;
        for v in self.voices.iter_mut() {
            v.amp.set(m.attack, m.decay, m.sustain, m.release, self.sr);
            v.fenv.set(m.attack.min(0.05), m.fenv_decay, 0.0, m.fenv_decay, self.sr);
        }
    }

    fn pitch_of(&self, key: u8) -> f32 {
        key as f32 + 12.0 * self.m.octave as f32
    }

    fn start(&mut self, i: usize, key: u8, vel: u8, glide_from: Option<f32>) {
        self.clock += 1;
        let target = self.pitch_of(key);
        let v = &mut self.voices[i];
        let fresh = v.amp.idle();
        v.key = key;
        v.vel = (vel as f32 / 127.0).powf(1.2);
        v.target = target;
        v.pitch = glide_from.unwrap_or(target);
        v.held = true;
        v.age = self.clock;
        if fresh {
            v.phases = [0.0, 0.31, 0.62, 0.17, 0.84];
            v.filt_l.reset();
            v.filt_r.reset();
        }
        v.amp.gate_on();
        v.fenv.gate_on();
    }

    /// A free voice, else the one that has sounded longest
    fn free_voice(&self) -> usize {
        if let Some(i) = self.voices.iter().position(|v| v.amp.idle()) {
            return i;
        }
        let released = self.voices.iter().enumerate().filter(|(_, v)| !v.held).min_by_key(|(_, v)| v.age);
        released.or_else(|| self.voices.iter().enumerate().min_by_key(|(_, v)| v.age)).map(|(i, _)| i).unwrap_or(0)
    }

    fn render_voice(v: &mut Voice, m: &Mapped, sr: f32, lfo: f32, glide_coef: f32, l: &mut [f32], r: &mut [f32]) {
        let n = m.unison;
        let norm = 1.0 / (n as f32).sqrt();
        // Each stacked oscillator's detune and place in the stereo field, the outer ones widest
        let mut detune = [0f32; MAX_UNISON];
        let mut gl = [0f32; MAX_UNISON];
        let mut gr = [0f32; MAX_UNISON];
        for u in 0..n {
            let pos = if n == 1 { 0.0 } else { u as f32 / (n - 1) as f32 * 2.0 - 1.0 };
            detune[u] = 2f32.powf(pos * m.detune_cents / 1200.0);
            let (a, b) = dsp::pan_gains(pos * m.spread);
            gl[u] = a * norm;
            gr[u] = b * norm;
        }
        let drive_norm = 1.0 / m.drive.tanh();
        // A resonant filter peaks at about 1/k at its cutoff: brought down as the resonance rises, so turning it up
        // sharpens the sound without making it louder
        let res_gain = (m.res_k / 2.0).sqrt();
        // The vibrato is the block's (one LFO value), and the oscillators' steps change only while the pitch glides:
        // worked out again only then, two powf and a division an oscillator a sample saved (#5317). Bit for bit the
        // same sound: the same sums of the same pitch.
        let vibrato = 2f32.powf(lfo * m.vibrato_cents / 1200.0);
        let (mut at_pitch, mut hz, mut dts) = (f32::NAN, 0.0, [0f32; MAX_UNISON]);
        for i in 0..l.len() {
            if v.countdown == 0 {
                v.countdown = CONTROL_EVERY;
                let fenv = v.fenv.level * (0.4 + 0.6 * v.vel);
                let key_oct = (v.pitch - 60.0) / 12.0 * m.key_track;
                let oct = key_oct + fenv * m.fenv_oct + lfo * m.lfo_filter_oct;
                // Never under the note itself: Bright's dark end (60 Hz, which the keyboard tracking lifts only part
                // of the way) took high notes 20 dB and more down, heard as the sound gone (#5295)
                let cutoff = (m.cutoff * 2f32.powf(oct)).max(dsp::key_hz(v.pitch) * CUTOFF_OVER_NOTE);
                v.filt_l.set(cutoff, m.res_k, sr);
                v.filt_r.set(cutoff, m.res_k, sr);
            }
            v.countdown -= 1;
            v.pitch = v.target + (v.pitch - v.target) * glide_coef;
            if v.pitch != at_pitch {
                at_pitch = v.pitch;
                hz = dsp::key_hz(v.pitch) * vibrato;
                for u in 0..n {
                    dts[u] = (hz * detune[u] / sr).min(0.49);
                }
            }
            let (mut sl, mut sr_) = (0.0, 0.0);
            for u in 0..n {
                let dt = dts[u];
                let s = dsp::morph(m.wave, v.phases[u], dt);
                v.phases[u] = (v.phases[u] + dt).fract();
                sl += s * gl[u];
                sr_ += s * gr[u];
            }
            if m.sub > 0.0 {
                let s = dsp::sine(v.sub_phase) * m.sub * 0.7;
                v.sub_phase = (v.sub_phase + hz * 0.5 / sr).fract();
                sl += s;
                sr_ += s;
            }
            if m.drive > 1.01 {
                sl = (sl * m.drive).tanh() * drive_norm;
                sr_ = (sr_ * m.drive).tanh() * drive_norm;
            }
            let a = v.amp.tick() * v.vel * VOICE_GAIN * res_gain;
            v.fenv.tick();
            l[i] += v.filt_l.tick(sl).low * a;
            r[i] += v.filt_r.tick(sr_).low * a;
            if v.amp.idle() {
                break;
            }
        }
    }
}

impl Instrument for Synth {
    fn note_on(&mut self, key: u8, vel: u8) {
        if self.m.mono {
            let from = self.voices.iter().find(|v| !v.amp.idle()).map(|v| v.pitch);
            self.held.retain(|&k| k != key);
            self.held.push(key);
            // Legato: a note over a held one glides there without starting the envelope again
            let legato = self.voices[0].held && !self.voices[0].amp.idle();
            if legato && self.m.glide > 0.0 {
                let p = self.pitch_of(key);
                let v = &mut self.voices[0];
                v.key = key;
                v.target = p;
            } else {
                for v in self.voices.iter_mut().skip(1) {
                    v.amp.gate_off();
                }
                let from = if self.m.glide > 0.0 { from } else { None };
                self.start(0, key, vel, from);
            }
            return;
        }
        let i = self.free_voice();
        self.start(i, key, vel, None);
    }

    fn note_off(&mut self, key: u8) {
        if self.m.mono {
            self.held.retain(|&k| k != key);
            if self.voices[0].key == key {
                if let Some(&back) = self.held.last() {
                    let p = self.pitch_of(back);
                    let v = &mut self.voices[0];
                    v.key = back;
                    v.target = p;
                    if self.m.glide <= 0.0 {
                        v.pitch = p;
                    }
                } else {
                    self.voices[0].held = false;
                    self.voices[0].amp.gate_off();
                }
            }
            return;
        }
        for v in self.voices.iter_mut().filter(|v| v.held && v.key == key) {
            v.held = false;
            v.amp.gate_off();
            v.fenv.gate_off();
        }
    }

    fn all_off(&mut self, hard: bool) {
        self.held.clear();
        for v in self.voices.iter_mut() {
            v.held = false;
            if hard {
                *v = Voice::default();
            } else {
                v.amp.gate_off();
            }
        }
        if hard {
            self.apply_envs();
        }
    }

    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        l.fill(0.0);
        r.fill(0.0);
        let n = l.len() as f32;
        let lfo = dsp::sine(self.lfo_phase);
        self.lfo_phase = (self.lfo_phase + self.m.lfo_hz * n / self.sr).fract();
        let glide_coef = if self.m.glide > 0.0 { dsp::fall_coef(self.m.glide, self.sr) } else { 0.0 };
        let (m, sr) = (self.m, self.sr);
        for v in self.voices.iter_mut().filter(|v| !v.amp.idle()) {
            Self::render_voice(v, &m, sr, lfo, glide_coef, l, r);
        }
    }

    fn set_synth(&mut self, p: &SynthParams) {
        let was_mono = self.m.mono;
        self.m = synth_map::map(p);
        if was_mono != self.m.mono {
            self.all_off(false);
        }
        self.apply_envs();
    }
}
