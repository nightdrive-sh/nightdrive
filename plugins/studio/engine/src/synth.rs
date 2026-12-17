// Studio's own synth: up to 16 voices, each a stack of detuned oscillators (morphing sine → square), a sub and noise,
// through drive and a resonant low-pass with its own envelope, an amp envelope, and a wobble (LFO) for each of the
// rows that has one: the level (tremolo), the filter, the pitch (vibrato) and the voice's place (#5364). The mod
// wheel adds vibrato, brightness or width. What its controls mean is synth_map.rs's and synth_rows.rs's; this file only
// plays it.
use crate::dsp::{self, Env, Svf, WheelBend};
use crate::instrument::Instrument;
use crate::project::SynthParams;
use crate::synth_map::{self, Mapped, MAX_UNISON};

const VOICES: usize = 16;
const VOICE_GAIN: f32 = 0.4;
/// The filter's cutoff is never under the note's own pitch times this, so the darkest setting keeps its fundamental
const CUTOFF_OVER_NOTE: f32 = 1.0;
/// The filter's coefficients are worked out every this many samples: tan() per sample costs much and nobody hears it
const CONTROL_EVERY: usize = 16;
/// How hard a note sounds when its velocity is set not to count (Playing's Harder: off): as played at 100
const FLAT_VEL: f32 = 0.751;
const NOISE_GAIN: f32 = 0.5;
/// The mod wheel at the top: this much vibrato (at its own rate), this many octaves brighter, this much more detune
const WHEEL_VIBRATO: u8 = 0;
const WHEEL_BRIGHT: u8 = 1;
const WHEEL_WIDE: u8 = 2;
const WHEEL_CENTS: f32 = 40.0;
const WHEEL_VIBRATO_HZ: f32 = 5.5;
const WHEEL_OCT: f32 = 3.0;
const WHEEL_DETUNE: f32 = 30.0;

/// A block's wobbles (each −1–1, one value a block) and the mod wheel
struct Block {
    filt: f32,
    vib: f32,
    trem: f32,
    pan: f32,
    wheel_vib: f32,
    wheel: f32,
    /// The pitch wheel's bend, semitones
    pitch_wheel: f32,
}

#[derive(Clone, Copy)]
struct Voice {
    key: u8,
    vel: f32,
    /// The note's pitch in semitones (a float, for glide) and where it glides to
    pitch: f32,
    target: f32,
    phases: [f32; MAX_UNISON],
    sub_phase: f32,
    /// The bend still left (semitones), sliding to 0; the wave's move still to come (1 at the start, falling to 0)
    bend: f32,
    shift_left: f32,
    /// Samples since the note started, for the vibrato's fade in
    since: u32,
    noise: u32,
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
            bend: 0.0,
            shift_left: 0.0,
            since: 0,
            noise: 0x9e37_79b9,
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
    /// The rows' wobbles: the filter's, the vibrato's, the tremolo's and the pan's (the macros run the first two in step),
    /// and the wheel's vibrato
    lfo_phase: [f32; 5],
    /// The mod wheel, 0–1
    wheel: f32,
    pitch_wheel: WheelBend,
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
            lfo_phase: [0.0; 5],
            wheel: 0.0,
            pitch_wheel: WheelBend::default(),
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
            v.fenv.set(m.fenv_attack, m.fenv_decay, 0.0, m.fenv_decay, self.sr);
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
        v.bend = self.m.bend;
        v.shift_left = 1.0;
        v.since = 0;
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

    fn render_voice(v: &mut Voice, m: &Mapped, sr: f32, b: &Block, glide_coef: f32, l: &mut [f32], r: &mut [f32]) {
        let n = m.unison;
        let norm = 1.0 / (n as f32).sqrt();
        // The wheel set to Wider spreads and detunes the stack further; else these add nothing
        let wide = if m.wheel == WHEEL_WIDE { b.wheel } else { 0.0 };
        let detune_cents = m.detune_cents + wide * WHEEL_DETUNE;
        let spread = m.spread.max(wide);
        // Each stacked oscillator's detune and place in the stereo field, the outer ones widest
        let mut detune = [0f32; MAX_UNISON];
        let mut gl = [0f32; MAX_UNISON];
        let mut gr = [0f32; MAX_UNISON];
        for u in 0..n {
            let pos = if n == 1 { 0.0 } else { u as f32 / (n - 1) as f32 * 2.0 - 1.0 };
            detune[u] = 2f32.powf(pos * detune_cents / 1200.0);
            let (a, b) = dsp::pan_gains(pos * spread);
            gl[u] = a * norm;
            gr[u] = b * norm;
        }
        let drive_norm = 1.0 / m.drive.tanh();
        // A resonant filter peaks at about 1/k at its cutoff: brought down as the resonance rises, so turning it up
        // sharpens the sound without making it louder
        let res_gain = (m.res_k / 2.0).sqrt();
        // The vibrato is the block's (one LFO value), faded in from the note's start, and the oscillators' steps change
        // only while the pitch glides or bends: worked out again only then, two powf and a division an oscillator a
        // sample saved (#5317). Bit for bit the same sound: the same sums of the same pitch.
        let fade = if m.vib_fade > 0.0 { (v.since as f32 / (m.vib_fade * sr)).min(1.0) } else { 1.0 };
        let mut cents = b.vib * (m.vibrato_cents * fade);
        if m.wheel == WHEEL_VIBRATO && b.wheel > 0.0 {
            cents += b.wheel_vib * b.wheel * WHEEL_CENTS;
        }
        let vibrato = 2f32.powf(cents / 1200.0);
        let wheel_oct = if m.wheel == WHEEL_BRIGHT { b.wheel * WHEEL_OCT } else { 0.0 };
        let vel = if m.vel_amp { v.vel } else { FLAT_VEL };
        let fenv_vel = 0.4 + 0.6 * if m.vel_bright { v.vel } else { FLAT_VEL };
        let trem = if m.trem_depth > 0.0 { 1.0 - m.trem_depth * (0.5 - 0.5 * b.trem) } else { 1.0 };
        // The voice swinging left and right, its level in the middle kept
        let (pl, pr) = if m.pan_wobble > 0.0 {
            let (a, c) = dsp::pan_gains(b.pan * m.pan_wobble);
            let mid = dsp::pan_gains(0.0).0;
            (a / mid, c / mid)
        } else {
            (1.0, 1.0)
        };
        let bend_coef = dsp::fall_coef(m.bend_time, sr);
        let shift_coef = dsp::fall_coef(m.shift_time, sr / CONTROL_EVERY as f32);
        let mut wave = (m.wave + m.shift * (1.0 - v.shift_left)).clamp(0.0, 1.0);
        let (mut at_pitch, mut hz, mut dts) = (f32::NAN, 0.0, [0f32; MAX_UNISON]);
        for i in 0..l.len() {
            if v.countdown == 0 {
                v.countdown = CONTROL_EVERY;
                let fenv = v.fenv.level * fenv_vel;
                let key_oct = (v.pitch - 60.0) / 12.0 * m.key_track;
                let oct = key_oct + fenv * m.fenv_oct + b.filt * m.lfo_filter_oct + wheel_oct;
                // Never under the note itself: Bright's dark end (60 Hz, which the keyboard tracking lifts only part
                // of the way) took high notes 20 dB and more down, heard as the sound gone (#5295)
                let cutoff = (m.cutoff * 2f32.powf(oct)).max(dsp::key_hz(v.pitch) * CUTOFF_OVER_NOTE);
                v.filt_l.set(cutoff, m.res_k, sr);
                v.filt_r.set(cutoff, m.res_k, sr);
                if m.shift != 0.0 {
                    v.shift_left *= shift_coef;
                    wave = (m.wave + m.shift * (1.0 - v.shift_left)).clamp(0.0, 1.0);
                }
            }
            v.countdown -= 1;
            v.pitch = v.target + (v.pitch - v.target) * glide_coef;
            if v.bend != 0.0 {
                v.bend *= bend_coef;
                if v.bend.abs() < 1e-4 {
                    v.bend = 0.0;
                }
            }
            let p = v.pitch + v.bend + b.pitch_wheel;
            if p != at_pitch {
                at_pitch = p;
                hz = dsp::key_hz(p) * vibrato;
                for u in 0..n {
                    dts[u] = (hz * detune[u] / sr).min(0.49);
                }
            }
            let (mut sl, mut sr_) = (0.0, 0.0);
            for u in 0..n {
                let dt = dts[u];
                let s = dsp::morph(wave, v.phases[u], dt);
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
            if m.noise > 0.0 {
                // xorshift: white noise without a table or an allocation
                v.noise ^= v.noise << 13;
                v.noise ^= v.noise >> 17;
                v.noise ^= v.noise << 5;
                let s = (v.noise as f32 / u32::MAX as f32 * 2.0 - 1.0) * m.noise * NOISE_GAIN;
                sl += s;
                sr_ += s;
            }
            if m.drive > 1.01 {
                sl = (sl * m.drive).tanh() * drive_norm;
                sr_ = (sr_ * m.drive).tanh() * drive_norm;
            }
            let a = v.amp.tick() * vel * VOICE_GAIN * res_gain * trem;
            v.fenv.tick();
            l[i] += v.filt_l.tick(sl).low * a * pl;
            r[i] += v.filt_r.tick(sr_).low * a * pr;
            if v.amp.idle() {
                break;
            }
        }
        v.since = v.since.saturating_add(l.len() as u32);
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
            // Stopped twice: the wheel back down too, as a panic should leave nothing on
            self.wheel = 0.0;
            self.pitch_wheel.reset();
            self.apply_envs();
        }
    }

    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        l.fill(0.0);
        r.fill(0.0);
        let n = l.len() as f32;
        let m = self.m;
        let ph = self.lfo_phase;
        let b = Block {
            filt: dsp::sine(ph[0]),
            vib: dsp::sine(ph[1]),
            trem: dsp::sine(ph[2]),
            pan: dsp::sine(ph[3]),
            wheel_vib: dsp::sine(ph[4]),
            wheel: self.wheel,
            pitch_wheel: self.pitch_wheel.next(l.len(), self.sr),
        };
        let rates = [m.filter_hz, m.vib_hz, m.trem_hz, m.pan_hz, WHEEL_VIBRATO_HZ];
        for (p, hz) in self.lfo_phase.iter_mut().zip(rates) {
            *p = (*p + hz * n / self.sr).fract();
        }
        let glide_coef = if m.glide > 0.0 { dsp::fall_coef(m.glide, self.sr) } else { 0.0 };
        let sr = self.sr;
        for v in self.voices.iter_mut().filter(|v| !v.amp.idle()) {
            Self::render_voice(v, &m, sr, &b, glide_coef, l, r);
        }
    }

    fn wheel(&mut self, v: f32) {
        self.wheel = v.clamp(0.0, 1.0);
    }

    fn bend(&mut self, semis: f32) {
        self.pitch_wheel.set(semis);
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
