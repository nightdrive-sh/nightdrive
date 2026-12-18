// Recorded instruments from a General MIDI SoundFont (piano, bass, strings… and the sampled drum kits), played by
// rustysynth. The SoundFont is looked for where Fedora and Ubuntu put one, and in Studio's own folder for a better one.
use crate::dsp::{WheelBend, PITCH_WHEEL_SEMIS};
use crate::instrument::Instrument;
use crate::pieces::Pieces;
use crate::project::SoundParams;
use crate::sampled_pieces::KitPieces;
use crate::sampled_shape::{
    attack_samples, expression, rate_for_release, release_extra, Envelopes, Phase, Shaper, CHANNELS,
};
use rustysynth::{SoundFont, Synthesizer, SynthesizerSettings};
use std::fs::File;
use std::io::BufReader;
use std::path::PathBuf;
use std::sync::Arc;

/// Where a SoundFont is looked for, first found wins: STUDIO_SOUNDFONT, any .sf2 in Studio's folder (GeneralUser GS,
/// which the window offers to download (soundfont_get.py), or a user's own choice), then the distributions' General
/// MIDI sets (Fedora: fluid-soundfont-gm; Ubuntu: the same name). The flag: chosen (the first two), not the system's.
fn candidates() -> Vec<(PathBuf, bool)> {
    let mut out = Vec::new();
    if let Some(p) = std::env::var_os("STUDIO_SOUNDFONT").filter(|p| !p.is_empty()) {
        out.push((PathBuf::from(p), true));
    }
    // An empty XDG_DATA_HOME is unset, as soundfont_get.py and the XDG spec take it: else the download would land where
    // the engine never looks
    let data = std::env::var_os("XDG_DATA_HOME")
        .filter(|d| !d.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(std::env::var("HOME").unwrap_or_default()).join(".local/share"));
    if let Ok(dir) = std::fs::read_dir(data.join("nightdrive/studio/soundfonts")) {
        let mut own: Vec<PathBuf> =
            dir.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == "sf2")).collect();
        own.sort();
        out.extend(own.into_iter().map(|p| (p, true)));
    }
    for p in [
        "/usr/share/soundfonts/default.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2",
        "/usr/share/sounds/sf2/default-GM.sf2",
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    ] {
        out.push((PathBuf::from(p), false));
    }
    out
}

const SAMPLED_GAIN: f32 = 3.0;

pub struct SoundBank {
    pub font: Arc<SoundFont>,
    pub name: String,
    /// The file it was read from, as found
    pub path: PathBuf,
    /// Chosen (STUDIO_SOUNDFONT or Studio's folder), not the system's: the window offers a better one only over that
    pub own: bool,
}

impl SoundBank {
    pub fn find() -> Option<SoundBank> {
        for (p, own) in candidates() {
            let Ok(f) = File::open(&p) else { continue };
            match SoundFont::new(&mut BufReader::new(f)) {
                Ok(font) => {
                    // Fedora's default.sf2 is a link to FluidR3_GM.sf2: the name shown is the file's own. The path stays
                    // as found, so one linked into Studio's folder is still the user's own there.
                    let real = std::fs::canonicalize(&p).unwrap_or_else(|_| p.clone());
                    let name = real.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
                    return Some(SoundBank { font: Arc::new(font), name, path: p, own });
                }
                Err(e) => eprintln!("nightstudio-engine: {} is not a SoundFont I can read: {e:?}", p.display()),
            }
        }
        None
    }
}

pub struct Sampled {
    synth: Synthesizer,
    channel: i32,
    drums: bool,
    sr: f32,
    sound: SoundParams,
    /// Attack in samples and the seconds Release adds, worked out when the knobs change
    attack: f32,
    release: f32,
    /// The instrument's own release for each key, in seconds: Release lengthens it
    own_release: [f32; 128],
    env: Envelopes,
    shaper: Shaper,
    /// The Expression each per-note channel was last given, so it is sent only when it changes
    sent: [i32; 16],
    /// The keys held, a bit each: Brightness's filter follows the highest
    held: u128,
    /// The pitch wheel (#5372), and the 14-bit bend last sent to the SoundFont player's channels
    pitch_wheel: WheelBend,
    sent_bend: i32,
    /// A drum kit's pieces on channels of their own (#5431, sampled_pieces.rs)
    pieces: Option<KitPieces>,
}

/// A channel's starting Expression (127, 0): what a channel at full gain is given back
const FULL: i32 = 127 << 7;
/// A pitch bend message's no bend
const CENTRE: i32 = 8192;

impl Sampled {
    /// drums: the SoundFont's drum bank on MIDI channel 10, program = the kit; else a melodic program on channel 1, and
    /// on the channels Attack and Release give each note (sampled_shape::CHANNELS)
    pub fn new(bank: &SoundBank, sr: f32, program: u8, drums: bool) -> Self {
        let mut settings = SynthesizerSettings::new(sr as i32);
        // Studio's own Reverb and Delay are effects a track or the master adds (#5382): the SoundFont player's would
        // double them, and couldn't be turned
        settings.enable_reverb_and_chorus = false;
        settings.block_size = 64;
        let mut synth = Synthesizer::new(&bank.font, &settings).expect("valid synth settings");
        let channel = if drums { 9 } else { 0 };
        synth.process_midi_message(channel, 0xC0, program as i32, 0);
        if !drums {
            for ch in CHANNELS {
                synth.process_midi_message(ch, 0xC0, program as i32, 0);
            }
        }
        let pieces = drums.then(|| KitPieces::new(&mut synth, &bank.font, program));
        Sampled {
            synth,
            channel,
            drums,
            sr,
            sound: SoundParams::default(),
            attack: 0.0,
            release: 0.0,
            own_release: if drums { [0.0; 128] } else { own_release(&bank.font, program) },
            env: Envelopes::new(),
            shaper: Shaper::new(sr),
            sent: [FULL; 16],
            held: 0,
            pitch_wheel: WheelBend::default(),
            sent_bend: CENTRE,
            pieces,
        }
    }

    /// Notes get channels of their own only while Attack or Release is turned; at their defaults every note plays on
    /// channel 1 as it always has, so the sound is the SoundFont's own to the sample
    fn per_note(&self) -> bool {
        self.attack > 0.0 || self.release > 0.0
    }

    /// The channels free for a note with its own envelope
    #[cfg(test)]
    pub fn idle_slots(&self) -> usize {
        self.env.slots.iter().filter(|s| s.phase == Phase::Idle).count()
    }

    /// A let-go key's fade per sample, 0 to hand it straight to the instrument's own release (Release at 0)
    fn rate(&self, key: u8) -> f32 {
        if self.release > 0.0 {
            rate_for_release(self.own_release[key as usize & 127], self.release, self.sr)
        } else {
            0.0
        }
    }

    /// The filter follows the highest key held; with none held it stays on the last, as the tails ring on
    fn follow(&mut self) {
        if self.held != 0 {
            self.shaper.follow(127 - self.held.leading_zeros() as u8);
        }
    }

    fn set_expression(&mut self, ch: i32, gain: f32) {
        let v = expression(gain);
        if self.sent[ch as usize] != v {
            self.sent[ch as usize] = v;
            self.synth.process_midi_message(ch, 0xB0, 0x0B, v >> 7);
            self.synth.process_midi_message(ch, 0xB0, 0x2B, v & 0x7F);
        }
    }

    /// The pitch wheel's bend, glided (WheelBend), as pitch bend on every melodic channel: the player's range is
    /// General MIDI's ±2 semitones, dsp::PITCH_WHEEL_SEMIS
    fn send_bend(&mut self, n: usize) {
        let semis = self.pitch_wheel.next(n, self.sr);
        let v = (CENTRE as f32 + semis / PITCH_WHEEL_SEMIS * 8192.0).round().clamp(0.0, 16383.0) as i32;
        if v != self.sent_bend {
            self.sent_bend = v;
            for ch in std::iter::once(0).chain(CHANNELS) {
                self.synth.process_midi_message(ch, 0xE0, v & 0x7F, v >> 7);
            }
        }
    }

    /// Tune as RPN 1 (fine tuning, ±1 semitone in 14 bits; 8192 in tune) on every melodic channel
    fn set_tune(&mut self, tune: f32) {
        let v = (8192.0 + (tune.clamp(0.0, 1.0) - 0.5) * 2.0 * 8192.0).round().clamp(0.0, 16383.0) as i32;
        for ch in std::iter::once(0).chain(CHANNELS) {
            self.synth.process_midi_message(ch, 0xB0, 0x65, 0);
            self.synth.process_midi_message(ch, 0xB0, 0x64, 1);
            self.synth.process_midi_message(ch, 0xB0, 0x06, v >> 7);
            self.synth.process_midi_message(ch, 0xB0, 0x26, v & 0x7F);
            // Back to no parameter, so nothing else's data entry lands on the tuning
            self.synth.process_midi_message(ch, 0xB0, 0x65, 127);
            self.synth.process_midi_message(ch, 0xB0, 0x64, 127);
        }
    }
}

/// How long the program's own release is for each key (at velocity 100), as rustysynth works it out for a voice: the
/// instrument zone's time scaled by the preset zone's. The longest where zones overlap (layers)
fn own_release(font: &SoundFont, program: u8) -> [f32; 128] {
    let mut out = [0f32; 128];
    let Some(preset) =
        font.get_presets().iter().find(|p| p.get_bank_number() == 0 && p.get_patch_number() == program as i32)
    else {
        return out;
    };
    let instruments = font.get_instruments();
    for (key, own) in out.iter_mut().enumerate() {
        for pr in preset.get_regions().iter().filter(|r| r.contains(key as i32, 100)) {
            let Some(inst) = instruments.get(pr.get_instrument_id()) else { continue };
            for ir in inst.get_regions().iter().filter(|r| r.contains(key as i32, 100)) {
                *own = own.max(ir.get_release_volume_envelope() * pr.get_release_volume_envelope());
            }
        }
    }
    out
}

impl Instrument for Sampled {
    fn note_on(&mut self, key: u8, vel: u8) {
        if !self.drums {
            self.held |= 1 << (key & 127);
            self.follow();
        }
        if let Some(p) = &self.pieces {
            p.choke(&mut self.synth, key);
            self.synth.note_on(p.channel(key), key as i32, vel as i32);
            return;
        }
        if !self.per_note() {
            self.synth.note_on(self.channel, key as i32, vel as i32);
            return;
        }
        let own = rate_for_release(self.own_release[key as usize & 127], 0.0, self.sr);
        let Some(i) = self.env.take(key, self.attack, own) else {
            // Every channel holds a note still heard: this one plays as recorded rather than cut one of them
            self.synth.note_on(self.channel, key as i32, vel as i32);
            return;
        };
        let s = self.env.slots[i];
        // What last sounded on the channel is below hearing (or barely, when taken from a fade): stopped, so it
        // doesn't swell again with this note's Expression
        self.synth.note_off_all_channel(s.channel, true);
        self.set_expression(s.channel, s.gain);
        self.synth.note_on(s.channel, key as i32, vel as i32);
    }
    fn note_off(&mut self, key: u8) {
        self.synth.note_off(self.channel, key as i32);
        if let Some(p) = &self.pieces {
            // Struck on the drum channel before its piece moved to one of its own, or on that one
            let ch = p.channel(key);
            if ch != self.channel {
                self.synth.note_off(ch, key as i32);
            }
            return;
        }
        self.held &= !(1 << (key & 127));
        self.follow();
        let rate = self.rate(key);
        let synth = &mut self.synth;
        self.env.let_go(key, rate, |ch| synth.note_off(ch, key as i32));
    }
    fn all_off(&mut self, hard: bool) {
        self.held = 0;
        if hard || self.drums {
            self.synth.note_off_all(hard);
            self.env.clear();
            // A hard stop is also the engine's reset after a sample that wasn't a number: nothing of it stays
            self.shaper.reset();
            self.pitch_wheel.reset();
        } else {
            // Only channel 1 let go here: the notes on channels of their own go through Release below, where
            // letting go of every voice at once would cut their fades short to the instrument's own release
            self.synth.note_off_all_channel(self.channel, false);
            // Let go as if each key were: notes fade by Release as they would
            for i in 0..self.env.slots.len() {
                let s = self.env.slots[i];
                if s.phase == Phase::Held {
                    let rate = self.rate(s.key);
                    let synth = &mut self.synth;
                    self.env.let_go(s.key, rate, |ch| synth.note_off(ch, s.key as i32));
                }
            }
        }
    }
    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        if !self.drums {
            self.send_bend(l.len());
            let synth = &mut self.synth;
            self.env.advance(l.len(), self.attack, |ch, key| synth.note_off(ch, key as i32));
            for i in 0..self.env.slots.len() {
                let s = self.env.slots[i];
                // A released note's gain is only a reckoning of its level: its channel keeps the Expression it had
                if matches!(s.phase, Phase::Held | Phase::Fading) {
                    self.set_expression(s.channel, s.gain);
                }
            }
        }
        self.synth.render(l, r);
        // General MIDI sets are mixed quiet, for 16 channels at once: brought up level with Studio's synth
        for x in l.iter_mut().chain(r.iter_mut()) {
            *x *= SAMPLED_GAIN;
        }
        if !self.drums {
            self.shaper.process(&self.sound, l, r);
        }
    }
    /// A drum kit doesn't bend: its sounds are each a key's of their own
    fn bend(&mut self, semis: f32) {
        if !self.drums {
            self.pitch_wheel.set(semis);
        }
    }
    fn set_pieces(&mut self, p: &Pieces) {
        if let Some(k) = &mut self.pieces {
            k.set(&mut self.synth, p);
        }
    }
    fn set_sound(&mut self, p: &SoundParams) {
        if self.drums {
            return;
        }
        if p.tune != self.sound.tune {
            self.set_tune(p.tune);
        }
        self.attack = attack_samples(p, self.sr);
        self.release = release_extra(p);
        self.sound = p.clone();
    }
}

/// General MIDI's 128 instruments, for the window's list
pub const GM_NAMES: [&str; 128] = [
    "Grand Piano",
    "Bright Piano",
    "Electric Grand",
    "Honky-tonk Piano",
    "Electric Piano 1",
    "Electric Piano 2",
    "Harpsichord",
    "Clavinet",
    "Celesta",
    "Glockenspiel",
    "Music Box",
    "Vibraphone",
    "Marimba",
    "Xylophone",
    "Tubular Bells",
    "Dulcimer",
    "Drawbar Organ",
    "Percussive Organ",
    "Rock Organ",
    "Church Organ",
    "Reed Organ",
    "Accordion",
    "Harmonica",
    "Tango Accordion",
    "Nylon Guitar",
    "Steel Guitar",
    "Jazz Guitar",
    "Clean Guitar",
    "Muted Guitar",
    "Overdriven Guitar",
    "Distortion Guitar",
    "Guitar Harmonics",
    "Acoustic Bass",
    "Finger Bass",
    "Pick Bass",
    "Fretless Bass",
    "Slap Bass 1",
    "Slap Bass 2",
    "Synth Bass 1",
    "Synth Bass 2",
    "Violin",
    "Viola",
    "Cello",
    "Contrabass",
    "Tremolo Strings",
    "Pizzicato Strings",
    "Harp",
    "Timpani",
    "String Ensemble 1",
    "String Ensemble 2",
    "Synth Strings 1",
    "Synth Strings 2",
    "Choir Aahs",
    "Voice Oohs",
    "Synth Voice",
    "Orchestra Hit",
    "Trumpet",
    "Trombone",
    "Tuba",
    "Muted Trumpet",
    "French Horn",
    "Brass Section",
    "Synth Brass 1",
    "Synth Brass 2",
    "Soprano Sax",
    "Alto Sax",
    "Tenor Sax",
    "Baritone Sax",
    "Oboe",
    "English Horn",
    "Bassoon",
    "Clarinet",
    "Piccolo",
    "Flute",
    "Recorder",
    "Pan Flute",
    "Blown Bottle",
    "Shakuhachi",
    "Whistle",
    "Ocarina",
    "Square Lead",
    "Saw Lead",
    "Calliope Lead",
    "Chiff Lead",
    "Charang Lead",
    "Voice Lead",
    "Fifths Lead",
    "Bass + Lead",
    "New Age Pad",
    "Warm Pad",
    "Polysynth Pad",
    "Choir Pad",
    "Bowed Pad",
    "Metallic Pad",
    "Halo Pad",
    "Sweep Pad",
    "Rain",
    "Soundtrack",
    "Crystal",
    "Atmosphere",
    "Brightness",
    "Goblins",
    "Echoes",
    "Sci-fi",
    "Sitar",
    "Banjo",
    "Shamisen",
    "Koto",
    "Kalimba",
    "Bagpipe",
    "Fiddle",
    "Shanai",
    "Tinkle Bell",
    "Agogo",
    "Steel Drums",
    "Woodblock",
    "Taiko Drum",
    "Melodic Tom",
    "Synth Drum",
    "Reverse Cymbal",
    "Guitar Fret Noise",
    "Breath Noise",
    "Seashore",
    "Bird Tweet",
    "Telephone Ring",
    "Helicopter",
    "Applause",
    "Gunshot",
];
