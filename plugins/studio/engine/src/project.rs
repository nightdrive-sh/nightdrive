// A song as the window keeps it and saves it (a .studio file is this as JSON). The engine reads only what makes sound;
// the window's own keys (scale, view) ride along untouched in `extra`, so saving through the engine keeps them.
use serde::{de::Error, Deserialize, Deserializer, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;

/// A whole number from any JSON number: the window's JavaScript has only one kind of number, and a computed one can
/// come as 2.0 (or 1.9999) where 2 is meant
fn int<'de, D: Deserializer<'de>, T: TryFrom<i64>>(d: D) -> Result<T, D::Error> {
    let v = f64::deserialize(d)?;
    T::try_from(v.round() as i64).map_err(|_| D::Error::custom(format!("{v} is out of range")))
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Project {
    pub version: u32,
    pub name: String,
    pub tempo: f64,
    #[serde(deserialize_with = "int")]
    pub bars: u32,
    #[serde(rename = "beatsPerBar")]
    #[serde(deserialize_with = "int")]
    pub beats_per_bar: u32,
    /// The loop the transport plays round, in beats; end 0 = the whole song
    #[serde(rename = "loopStart")]
    pub loop_start: f64,
    #[serde(rename = "loopEnd")]
    pub loop_end: f64,
    pub tracks: Vec<Track>,
    /// The master's effects, in order, over the whole mix before its limiter (#5382), as a track's own are; none
    /// written out. A song from before them may have the shared reverb's and delay's `reverb` and `delay` here, which
    /// nothing reads any more (`extra` keeps them until the window drops them on open).
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub effects: Vec<Effect>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

impl Default for Project {
    fn default() -> Self {
        Project {
            version: 1,
            name: "Untitled".into(),
            tempo: 110.0,
            bars: 8,
            beats_per_bar: 4,
            loop_start: 0.0,
            loop_end: 0.0,
            tracks: Vec::new(),
            effects: Vec::new(),
            extra: BTreeMap::new(),
        }
    }
}

impl Project {
    pub fn song_beats(&self) -> f64 {
        (self.bars.max(1) * self.beats_per_bar.max(1)) as f64
    }
    /// The loop in beats: the song unless a shorter loop inside it is set
    pub fn loop_range(&self) -> (f64, f64) {
        let song = self.song_beats();
        if self.loop_end > self.loop_start + 0.01 && self.loop_end <= song {
            (self.loop_start.max(0.0), self.loop_end)
        } else {
            (0.0, song)
        }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Synth,
    Drums,
    Sampled,
    /// Studio's FM synth (fm.rs), its controls in `fm`
    Fm,
    /// Recorded sound (#5318): its clips in `clips`, its input in `input`
    Audio,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Track {
    #[serde(deserialize_with = "int")]
    pub id: u32,
    pub name: String,
    pub kind: Kind,
    /// Drums: a kit id from drums::KITS
    pub kit: String,
    /// Sampled: a General MIDI program, 0–127
    #[serde(deserialize_with = "int")]
    pub program: u8,
    pub synth: SynthParams,
    /// Sampled: the knobs over the SoundFont's instrument
    pub sound: SoundParams,
    /// Fm: its controls (a song from before it has none: the defaults)
    pub fm: FmParams,
    pub volume: f32,
    pub pan: f32,
    pub mute: bool,
    pub solo: bool,
    pub notes: Vec<Note>,
    /// Its own effects, in order, before the mix (#5299): a song from before them has none, and none are written out
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub effects: Vec<Effect>,
    /// Audio: its recorded clips on the timeline (#5318); none on other kinds, and none written out
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub clips: Vec<Clip>,
    /// Effects on some of its notes (#5367): each group's chain, which the notes whose `fx` is its id go through before
    /// the track's own effects; none written out
    #[serde(rename = "noteFx", skip_serializing_if = "Vec::is_empty")]
    pub note_fx: Vec<NoteFx>,
    /// Drums: its kit's pieces' own Volume and Pan (#5431, pieces.rs), only those turned; none written out
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub pieces: Vec<Piece>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

/// One piece of a drum track's kit (#5431): its key, its Volume in dB (−30 to +4) and its Pan (−1 to 1), each 0 (as
/// the kit has it) when left out
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Piece {
    #[serde(deserialize_with = "int")]
    pub key: u8,
    #[serde(default)]
    pub gain: f32,
    #[serde(default)]
    pub pan: f32,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

/// A note-effect group (#5367): its id (a note's `fx`, unique on the track, never 0) and its effects in order, as a
/// track's own are
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct NoteFx {
    #[serde(deserialize_with = "int")]
    pub id: u32,
    #[serde(default)]
    pub effects: Vec<Effect>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

/// A piece of a recorded WAV file on an audio track's timeline (#5318): `file` relative to the songs' folder, `start` in
/// beats, `offset` and `len` in seconds into the file. In seconds rather than beats, as a recording plays at its own
/// speed whatever the tempo: a tempo changed moves its start with the bars, and it still sounds as it was played.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Clip {
    pub file: String,
    pub start: f64,
    #[serde(default)]
    pub offset: f64,
    pub len: f64,
    /// Its own level in dB (#5319), before the track's effects and Volume: 0, as recorded, isn't written out
    #[serde(default, skip_serializing_if = "is_zero")]
    pub gain: f64,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}
fn is_zero(v: &f64) -> bool {
    *v == 0.0
}

/// One of a track's effects as the song has it: its kind (fx_kinds.rs), whether it is on, and its knobs by name, each
/// 0–1. A kind or knob the engine doesn't know is kept as it is, so a song from a newer Studio saves unchanged; a knob
/// that isn't a number (a NaN the window wrote as null) is at its default rather than failing the whole song.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Effect {
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default = "yes")]
    pub on: bool,
    #[serde(default)]
    pub params: BTreeMap<String, Value>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}
fn yes() -> bool {
    true
}

impl Default for Track {
    fn default() -> Self {
        Track {
            id: 0,
            name: "Track".into(),
            kind: Kind::Synth,
            kit: "808".into(),
            program: 0,
            synth: SynthParams::default(),
            sound: SoundParams::default(),
            fm: FmParams::default(),
            volume: 0.8,
            pan: 0.0,
            mute: false,
            solo: false,
            notes: Vec::new(),
            effects: Vec::new(),
            clips: Vec::new(),
            note_fx: Vec::new(),
            pieces: Vec::new(),
            extra: BTreeMap::new(),
        }
    }
}

impl Track {
    /// What decides the instrument object: a change here builds a new one, anything else only sets its knobs
    pub fn instrument_key(&self) -> String {
        match self.kind {
            Kind::Synth => "synth".into(),
            Kind::Drums => format!("drums:{}", self.kit),
            Kind::Sampled => format!("sampled:{}", self.program),
            Kind::Fm => "fm".into(),
            Kind::Audio => "audio".into(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Note {
    /// Start, in beats from the song's start
    pub t: f64,
    pub len: f64,
    #[serde(deserialize_with = "int")]
    pub key: u8,
    #[serde(default = "default_vel", deserialize_with = "int")]
    pub vel: u8,
    /// Its note-effect group's id (#5367, Track::note_fx), 0 for none: not written out then
    #[serde(default, deserialize_with = "int", skip_serializing_if = "is_none_fx")]
    pub fx: u32,
}
fn default_vel() -> u8 {
    100
}
fn is_none_fx(v: &u32) -> bool {
    *v == 0
}

/// The synth's controls, as the window shows them: each 0–1 and named for what it does to the sound, not for the
/// circuit underneath (synth_map.rs turns them into oscillators, filter and envelopes).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default, rename_all = "camelCase")]
pub struct SynthParams {
    /// Sine → triangle → saw → square
    pub wave: f32,
    /// Dark → bright (the filter)
    pub bright: f32,
    /// Pluck → organ → pad (the envelope's shape)
    pub shape: f32,
    /// Short → long (how long it rings)
    pub length: f32,
    /// One thin voice → a wide stack of detuned ones
    pub width: f32,
    /// Still → wobbling (vibrato and filter sweep)
    pub motion: f32,
    /// Clean → snappy and driven
    pub bite: f32,
    // The fine tuning, under More
    pub sub: f32,
    pub resonance: f32,
    pub glide: f32,
    #[serde(deserialize_with = "int")]
    pub octave: i32,
    pub mono: bool,
    // The rows' knobs (#5364, synth_rows.rs), each 0–1 and set outright; one left out (null, or a song from before them)
    // is where the macros above put it. In the song as camelCase (ampRise, cutRest …).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_rise: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_fall: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_hold: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_tail: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_wobble: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amp_speed: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_rest: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_edge: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_peak: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_rise: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_fall: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_wobble: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_speed: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cut_follow: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pitch_bend: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pitch_slide: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pitch_wobble: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pitch_speed: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub pitch_fade: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tone_shift: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tone_over: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tone_grit: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tone_noise: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width_voices: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width_detune: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width_spread: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width_wobble: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width_speed: Option<f32>,
    /// Harder playing makes it louder, and brighter (the filter's envelope opens further)
    pub vel_loud: bool,
    pub vel_bright: bool,
    /// What the mod wheel does: 0 vibrato, 1 brighter, 2 wider
    #[serde(deserialize_with = "int")]
    pub wheel: u8,
}

impl Default for SynthParams {
    fn default() -> Self {
        SynthParams {
            wave: 0.67,
            bright: 0.55,
            shape: 0.3,
            length: 0.5,
            width: 0.3,
            motion: 0.0,
            bite: 0.3,
            sub: 0.0,
            resonance: 0.2,
            glide: 0.0,
            octave: 0,
            mono: false,
            amp_rise: None,
            amp_fall: None,
            amp_hold: None,
            amp_tail: None,
            amp_wobble: None,
            amp_speed: None,
            cut_rest: None,
            cut_edge: None,
            cut_peak: None,
            cut_rise: None,
            cut_fall: None,
            cut_wobble: None,
            cut_speed: None,
            cut_follow: None,
            pitch_bend: None,
            pitch_slide: None,
            pitch_wobble: None,
            pitch_speed: None,
            pitch_fade: None,
            tone_shift: None,
            tone_over: None,
            tone_grit: None,
            tone_noise: None,
            width_voices: None,
            width_detune: None,
            width_spread: None,
            width_wobble: None,
            width_speed: None,
            vel_loud: true,
            vel_bright: true,
            wheel: 0,
        }
    }
}

/// The knobs of a sampled track (a SoundFont instrument), each 0–1. Their defaults leave the instrument exactly as the
/// SoundFont plays it, so a song saved before them plays the same (sampled.rs, sampled_shape.rs).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct SoundParams {
    /// Dark → as recorded (a low-pass after the instrument; 1 leaves it out)
    pub bright: f32,
    /// None → ringing, at Brightness's cutoff
    pub resonance: f32,
    /// As recorded → a slow swell, each note on its own
    pub attack: f32,
    /// As recorded → a long fade after the key is let go
    pub release: f32,
    /// Clean → saturated
    pub drive: f32,
    /// A semitone flat → a semitone sharp; 0.5 in tune
    pub tune: f32,
}

impl Default for SoundParams {
    fn default() -> Self {
        SoundParams { bright: 1.0, resonance: 0.0, attack: 0.0, release: 0.0, drive: 0.0, tune: 0.5 }
    }
}

/// The FM synth's controls, each 0–1 and named for what is heard, as the synth's are (fm_map.rs turns them into four
/// operators' ratios, indices and envelopes). The defaults are an electric piano.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct FmParams {
    /// Soft → metallic (how hard the modulators drive: the brightness)
    pub tone: f32,
    /// Struck → held → swelling (the envelope)
    pub shape: f32,
    /// Harmonic → bell-like (the operators' ratios)
    pub bell: f32,
    /// Short → long (how long it rings)
    pub length: f32,
    /// Soft → hard (the attack's brightness: a hammer, a tine's ping)
    pub bite: f32,
    /// One voice → two detuned apart in stereo
    pub width: f32,
    /// Still → wobbling (vibrato and tremolo)
    pub motion: f32,
    // Under More
    pub glide: f32,
    #[serde(deserialize_with = "int")]
    pub octave: i32,
    pub mono: bool,
}

impl Default for FmParams {
    fn default() -> Self {
        FmParams {
            tone: 0.3,
            shape: 0.12,
            bell: 0.0,
            length: 0.55,
            bite: 0.55,
            width: 0.35,
            motion: 0.25,
            glide: 0.0,
            octave: 0,
            mono: false,
        }
    }
}
