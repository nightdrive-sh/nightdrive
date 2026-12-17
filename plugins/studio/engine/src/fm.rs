// Studio's FM synth: up to 16 voices of four sine operators in two stacks (fm_map.rs says what its controls do to
// them). Electric pianos, bells, FM basses and brass come from the same few controls; this file only plays them.
use crate::dsp::{self, Env, WheelBend};
use crate::fm_map::{self, Mapped};
use crate::instrument::Instrument;
use crate::project::FmParams;
use std::f32::consts::TAU;

const VOICES: usize = 16;
const VOICE_GAIN: f32 = 0.45;
/// The highest a modulator's sidebands may reach, as a share of the sample rate: past it they would fold back as
/// noise, so a high note is given less modulation (as a DX7's keyboard scaling would)
const NYQUIST_ROOM: f32 = 0.45;

#[derive(Clone, Copy)]
struct Voice {
    key: u8,
    /// Loudness from velocity, and what velocity leaves of the modulation (a soft note is darker)
    vel: f32,
    vel_index: f32,
    pitch: f32,
    target: f32,
    /// A's carrier and modulator, B's carrier and modulator
    ph: [f32; 4],
    /// A's modulator's last two outputs, for its feedback
    fb: [f32; 2],
    amp: Env,
    menv: Env,
    tine: Env,
    held: bool,
    age: u64,
}

impl Default for Voice {
    fn default() -> Self {
        Voice {
            key: 0,
            vel: 0.0,
            vel_index: 1.0,
            pitch: 60.0,
            target: 60.0,
            ph: [0.0; 4],
            fb: [0.0; 2],
            amp: Env::default(),
            menv: Env::default(),
            tine: Env::default(),
            held: false,
            age: 0,
        }
    }
}

pub struct Fm {
    sr: f32,
    m: Mapped,
    voices: [Voice; VOICES],
    lfo_phase: f32,
    pitch_wheel: WheelBend,
    clock: u64,
    /// Mono: the keys held, newest last, so letting go of one goes back to the one before
    held: Vec<u8>,
}

impl Fm {
    pub fn new(p: &FmParams, sr: f32) -> Self {
        let mut s = Fm {
            sr,
            m: fm_map::map(p),
            voices: [Voice::default(); VOICES],
            lfo_phase: 0.0,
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
            v.menv.set(m.mod_attack, m.mod_decay, m.mod_sustain, m.mod_release, self.sr);
            v.tine.set(0.0005, m.tine_decay, 0.0, m.tine_decay, self.sr);
        }
    }

    fn pitch_of(&self, key: u8) -> f32 {
        key as f32 + 12.0 * self.m.octave as f32
    }

    fn start(&mut self, i: usize, key: u8, vel: u8, glide_from: Option<f32>) {
        self.clock += 1;
        let target = self.pitch_of(key);
        let vi = self.m.vel_index;
        let v = &mut self.voices[i];
        let fresh = v.amp.idle();
        let x = vel as f32 / 127.0;
        v.key = key;
        v.vel = x.powf(1.2);
        v.vel_index = 1.0 - vi * (1.0 - x);
        v.target = target;
        v.pitch = glide_from.unwrap_or(target);
        v.held = true;
        v.age = self.clock;
        if fresh {
            // Every operator from zero: the same attack on every note, as an FM keyboard's
            v.ph = [0.0; 4];
            v.fb = [0.0; 2];
        }
        v.amp.gate_on();
        v.menv.gate_on();
        v.tine.gate_on();
    }

    /// A free voice, else the released one that has sounded longest, else the oldest
    fn free_voice(&self) -> usize {
        if let Some(i) = self.voices.iter().position(|v| v.amp.idle()) {
            return i;
        }
        let released = self.voices.iter().enumerate().filter(|(_, v)| !v.held).min_by_key(|(_, v)| v.age);
        released.or_else(|| self.voices.iter().enumerate().min_by_key(|(_, v)| v.age)).map(|(i, _)| i).unwrap_or(0)
    }

    fn release_voice(v: &mut Voice) {
        v.held = false;
        v.amp.gate_off();
        v.menv.gate_off();
        v.tine.gate_off();
    }

    /// One block of one voice: pitch, vibrato and tremolo hold for the block (the engine's are 32 samples). `glide`:
    /// the glide's coefficient for the block and the pitch wheel's bend (semitones)
    fn render_voice(
        v: &mut Voice,
        m: &Mapped,
        sr: f32,
        lfo: (f32, f32),
        glide: (f32, f32),
        l: &mut [f32],
        r: &mut [f32],
    ) {
        let (glide, wheel) = glide;
        v.pitch = v.target + (v.pitch - v.target) * glide;
        let hz = dsp::key_hz(v.pitch + wheel) * 2f32.powf(lfo.0 * m.vibrato_cents / 1200.0);
        let det = 2f32.powf(m.detune_cents / 1200.0);
        let (ha, hb) = (hz / det, hz * det);
        let dt = [ha / sr, ha * m.ratio_a / sr, hb * m.ratio_bc / sr, hb * m.ratio_bm / sr];
        // Higher notes get less modulation (softer and clean of folded-back sidebands), the tine none once its
        // modulator nears the top
        let keyscale = 2f32.powf(-(v.pitch - 60.0).max(0.0) / 30.0);
        let top = sr * NYQUIST_ROOM;
        let a_room = ((top / ha - 1.0) / m.ratio_a - 1.0).max(0.0);
        let index_a = (m.index_a * keyscale).min(a_room) * v.vel_index;
        let hammer = m.hammer * keyscale * v.vel_index;
        let tine_ok = ((top - hb * m.ratio_bm) / (sr * 0.15)).clamp(0.0, 1.0);
        let index_b = m.index_b * keyscale * v.vel_index * tine_ok;

        // A a little left and B right as Width opens, and the tremolo out of phase between the sides
        let gb = m.level_b / (1.0 + m.level_b);
        let ga = 1.0 - gb;
        let (al, ar) = dsp::pan_gains(-0.35 * m.spread);
        let (bl, br) = dsp::pan_gains(0.6 * m.spread);
        let gain = v.vel * VOICE_GAIN;
        let tl = gain * (1.0 - m.tremolo * 0.5 * (1.0 + lfo.0));
        let tr = gain * (1.0 - m.tremolo * 0.5 * (1.0 + lfo.1));
        let (a_l, a_r, b_l, b_r) = (ga * al * tl, ga * ar * tr, gb * bl * tl, gb * br * tr);

        for i in 0..l.len() {
            let amp = v.amp.tick();
            let menv = v.menv.tick();
            let tine = v.tine.tick();
            let fbv = (v.fb[0] + v.fb[1]) * 0.5 * m.feedback;
            let ma = (TAU * v.ph[1] + fbv).sin();
            v.fb[1] = v.fb[0];
            v.fb[0] = ma;
            let a = (TAU * v.ph[0] + (index_a * menv + hammer * tine) * ma).sin();
            let mb = (TAU * v.ph[3]).sin();
            let b = (TAU * v.ph[2] + index_b * tine * mb).sin();
            for (p, d) in v.ph.iter_mut().zip(dt) {
                *p = (*p + d).fract();
            }
            l[i] += (a * a_l + b * b_l) * amp;
            r[i] += (a * a_r + b * b_r) * amp;
            if v.amp.idle() {
                break;
            }
        }
    }
}

impl Instrument for Fm {
    fn note_on(&mut self, key: u8, vel: u8) {
        if self.m.mono {
            let from = self.voices.iter().find(|v| !v.amp.idle()).map(|v| v.pitch);
            self.held.retain(|&k| k != key);
            self.held.push(key);
            // Legato: a note over a held one glides there without striking again
            let legato = self.voices[0].held && !self.voices[0].amp.idle();
            if legato && self.m.glide > 0.0 {
                let p = self.pitch_of(key);
                let v = &mut self.voices[0];
                v.key = key;
                v.target = p;
            } else {
                for v in self.voices.iter_mut().skip(1) {
                    Self::release_voice(v);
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
                    Self::release_voice(&mut self.voices[0]);
                }
            }
            return;
        }
        for v in self.voices.iter_mut().filter(|v| v.held && v.key == key) {
            Self::release_voice(v);
        }
    }

    fn all_off(&mut self, hard: bool) {
        self.held.clear();
        for v in self.voices.iter_mut() {
            if hard {
                *v = Voice::default();
            } else {
                Self::release_voice(v);
            }
        }
        if hard {
            self.pitch_wheel.reset();
            self.apply_envs();
        }
    }

    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        l.fill(0.0);
        r.fill(0.0);
        let n = l.len() as f32;
        // Width sets the right side's tremolo apart from the left's, up to half a cycle: an auto-pan
        let lfo = (dsp::sine(self.lfo_phase), dsp::sine(self.lfo_phase + 0.5 * self.m.spread));
        self.lfo_phase = (self.lfo_phase + self.m.lfo_hz * n / self.sr).fract();
        let glide = if self.m.glide > 0.0 { dsp::fall_coef(self.m.glide, self.sr).powf(n) } else { 0.0 };
        let (m, sr) = (self.m, self.sr);
        let wheel = self.pitch_wheel.next(l.len(), sr);
        for v in self.voices.iter_mut().filter(|v| !v.amp.idle()) {
            Self::render_voice(v, &m, sr, lfo, (glide, wheel), l, r);
        }
    }

    fn bend(&mut self, semis: f32) {
        self.pitch_wheel.set(semis);
    }

    fn set_fm(&mut self, p: &FmParams) {
        let was_mono = self.m.mono;
        self.m = fm_map::map(p);
        if was_mono != self.m.mono {
            self.all_off(false);
        }
        self.apply_envs();
    }
}
