// The synth's rows (#5364): its sound by what is heard over one note's life (Loudness, Brightness, Pitch, Tone, Width),
// each a few knobs, 0–1, that set one of synth_map's numbers outright. A knob left out (None: every song and preset from
// before them) keeps the number the macros give it, so those play exactly as they did. The window draws the rows and
// shows each knob where the macros put it with the same curves (synthrows.js); synth_rows_fixture.json holds both sides'
// answers for the presets, so a curve changed on one side only fails a test.
use crate::project::SynthParams;
use crate::synth_map::{Mapped, MAX_UNISON};

/// A time knob: `lo` seconds at 0, doubling `octs` times across
#[derive(Clone, Copy)]
pub struct Span {
    pub lo: f32,
    pub octs: f32,
}

impl Span {
    pub fn at(self, v: f32) -> f32 {
        self.lo * 2f32.powf(v.clamp(0.0, 1.0) * self.octs)
    }
    #[cfg_attr(not(test), allow(dead_code))] // the window's side (synthrows.js); here for the tests
    pub fn knob(self, x: f32) -> f32 {
        ((x.max(1e-9) / self.lo).log2() / self.octs).clamp(0.0, 1.0)
    }
}

/// 1 ms to 4 s: an attack
pub const RISE: Span = Span { lo: 0.001, octs: 12.0 };
/// 12 ms to 12 s: a decay, a release (the macros' longest tail, Shape and Length full, is 11.3 s)
pub const FALL: Span = Span { lo: 0.012, octs: 10.0 };
/// 0.1 to 12.8 Hz: a wobble's speed
pub const RATE: Span = Span { lo: 0.1, octs: 7.0 };
/// 5 ms to 2.5 s: a bend's slide home
pub const SLIDE: Span = Span { lo: 0.005, octs: 9.0 };

// The other curves, each with its way back (for the knob a macro's number shows at)
pub fn cutoff(v: f32) -> f32 {
    60.0 * 2f32.powf(v.clamp(0.0, 1.0) * 8.3)
}
#[cfg_attr(not(test), allow(dead_code))]
pub fn cutoff_knob(hz: f32) -> f32 {
    ((hz / 60.0).log2() / 8.3).clamp(0.0, 1.0)
}
/// The filter's damping: 2 (none) down to 0.3 (ringing)
pub fn edge(v: f32) -> f32 {
    (2.0 - 1.7 * v.clamp(0.0, 1.0).powf(0.7)).max(0.3)
}
#[cfg_attr(not(test), allow(dead_code))]
pub fn edge_knob(k: f32) -> f32 {
    ((2.0 - k) / 1.7).clamp(0.0, 1.0).powf(1.0 / 0.7)
}
pub const PEAK_OCT: f32 = 6.0;
pub const FILTER_WOBBLE_OCT: f32 = 3.0;
pub const BEND_SEMI: f32 = 12.0;
pub const VIBRATO_CENTS: f32 = 50.0;
pub const FADE_SECS: f32 = 3.0;
pub const DETUNE_CENTS: f32 = 40.0;
pub fn drive(v: f32) -> f32 {
    1.0 + v.clamp(0.0, 1.0).powi(2) * 8.0
}
#[cfg_attr(not(test), allow(dead_code))]
pub fn drive_knob(d: f32) -> f32 {
    ((d - 1.0) / 8.0).max(0.0).sqrt().min(1.0)
}

/// The rows' knobs set on `m`, over what the macros made of it
pub fn apply(p: &SynthParams, m: &mut Mapped) {
    let set = |o: Option<f32>, f: &mut dyn FnMut(f32)| {
        if let Some(v) = o {
            f(v.clamp(0.0, 1.0))
        }
    };
    // Loudness
    set(p.amp_rise, &mut |v| m.attack = RISE.at(v));
    set(p.amp_fall, &mut |v| m.decay = FALL.at(v));
    set(p.amp_hold, &mut |v| m.sustain = v);
    set(p.amp_tail, &mut |v| m.release = FALL.at(v));
    set(p.amp_wobble, &mut |v| m.trem_depth = v);
    set(p.amp_speed, &mut |v| m.trem_hz = RATE.at(v));
    // Brightness
    set(p.cut_rest, &mut |v| m.cutoff = cutoff(v));
    set(p.cut_edge, &mut |v| m.res_k = edge(v));
    set(p.cut_peak, &mut |v| m.fenv_oct = v * PEAK_OCT);
    set(p.cut_rise, &mut |v| m.fenv_attack = RISE.at(v));
    set(p.cut_fall, &mut |v| m.fenv_decay = FALL.at(v));
    set(p.cut_wobble, &mut |v| m.lfo_filter_oct = v * FILTER_WOBBLE_OCT);
    set(p.cut_speed, &mut |v| m.filter_hz = RATE.at(v));
    set(p.cut_follow, &mut |v| m.key_track = v);
    // Pitch
    set(p.pitch_bend, &mut |v| m.bend = (v - 0.5) * 2.0 * BEND_SEMI);
    set(p.pitch_slide, &mut |v| m.bend_time = SLIDE.at(v));
    set(p.pitch_wobble, &mut |v| m.vibrato_cents = v * v * VIBRATO_CENTS);
    set(p.pitch_speed, &mut |v| m.vib_hz = RATE.at(v));
    set(p.pitch_fade, &mut |v| m.vib_fade = v * v * FADE_SECS);
    // Tone
    set(p.tone_shift, &mut |v| m.shift = (v - 0.5) * 2.0);
    set(p.tone_over, &mut |v| m.shift_time = FALL.at(v));
    set(p.tone_grit, &mut |v| m.drive = drive(v));
    set(p.tone_noise, &mut |v| m.noise = v);
    // Width
    set(p.width_voices, &mut |v| m.unison = (1 + (v * (MAX_UNISON - 1) as f32).round() as usize).min(MAX_UNISON));
    set(p.width_detune, &mut |v| m.detune_cents = v * DETUNE_CENTS);
    set(p.width_spread, &mut |v| m.spread = v);
    set(p.width_wobble, &mut |v| m.pan_wobble = v);
    set(p.width_speed, &mut |v| m.pan_hz = RATE.at(v));
}

/// Where each row's knob stands for a mapped sound: the window's answer for a sound none of whose knobs are set
/// (synthrows.js knobsOf), here for the fixture that checks the two agree, and for apply's round trip
#[cfg_attr(not(test), allow(dead_code))]
pub fn knobs(m: &Mapped) -> Vec<(&'static str, f32)> {
    vec![
        ("ampRise", RISE.knob(m.attack)),
        ("ampFall", FALL.knob(m.decay)),
        ("ampHold", m.sustain),
        ("ampTail", FALL.knob(m.release)),
        ("ampWobble", m.trem_depth),
        ("ampSpeed", RATE.knob(m.trem_hz)),
        ("cutRest", cutoff_knob(m.cutoff)),
        ("cutEdge", edge_knob(m.res_k)),
        ("cutPeak", (m.fenv_oct / PEAK_OCT).min(1.0)),
        ("cutRise", RISE.knob(m.fenv_attack)),
        ("cutFall", FALL.knob(m.fenv_decay)),
        ("cutWobble", (m.lfo_filter_oct / FILTER_WOBBLE_OCT).min(1.0)),
        ("cutSpeed", RATE.knob(m.filter_hz)),
        ("cutFollow", m.key_track),
        ("pitchBend", m.bend / BEND_SEMI / 2.0 + 0.5),
        ("pitchSlide", SLIDE.knob(m.bend_time)),
        ("pitchWobble", (m.vibrato_cents / VIBRATO_CENTS).sqrt().min(1.0)),
        ("pitchSpeed", RATE.knob(m.vib_hz)),
        ("pitchFade", (m.vib_fade / FADE_SECS).sqrt().min(1.0)),
        ("toneShift", m.shift / 2.0 + 0.5),
        ("toneOver", FALL.knob(m.shift_time)),
        ("toneGrit", drive_knob(m.drive)),
        ("toneNoise", m.noise),
        ("widthVoices", (m.unison - 1) as f32 / (MAX_UNISON - 1) as f32),
        ("widthDetune", (m.detune_cents / DETUNE_CENTS).min(1.0)),
        ("widthSpread", m.spread),
        ("widthWobble", m.pan_wobble),
        ("widthSpeed", RATE.knob(m.pan_hz)),
    ]
}
