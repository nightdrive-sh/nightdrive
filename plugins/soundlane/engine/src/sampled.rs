// Recorded instruments from a General MIDI SoundFont (piano, bass, strings… and the sampled drum kits), played by
// rustysynth. The SoundFont is looked for where Fedora and Ubuntu put one, and in Soundlane's own folder for a better one.
use crate::instrument::Instrument;
use rustysynth::{SoundFont, Synthesizer, SynthesizerSettings};
use std::fs::File;
use std::io::BufReader;
use std::path::PathBuf;
use std::sync::Arc;

/// Where a SoundFont is looked for, first found wins: SOUNDLANE_SOUNDFONT, any .sf2 in Soundlane's folder (a user's own
/// choice), then the distributions' General MIDI sets (Fedora: fluid-soundfont-gm; Ubuntu: the same name).
fn candidates() -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(p) = std::env::var("SOUNDLANE_SOUNDFONT") {
        out.push(PathBuf::from(p));
    }
    let data = std::env::var("XDG_DATA_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(std::env::var("HOME").unwrap_or_default()).join(".local/share"));
    if let Ok(dir) = std::fs::read_dir(data.join("soundlane/soundfonts")) {
        let mut own: Vec<PathBuf> =
            dir.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| e == "sf2")).collect();
        own.sort();
        out.extend(own);
    }
    for p in [
        "/usr/share/soundfonts/default.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2",
        "/usr/share/sounds/sf2/default-GM.sf2",
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    ] {
        out.push(PathBuf::from(p));
    }
    out
}

const SAMPLED_GAIN: f32 = 3.0;

pub struct SoundBank {
    pub font: Arc<SoundFont>,
    pub name: String,
}

impl SoundBank {
    pub fn find() -> Option<SoundBank> {
        for p in candidates() {
            let Ok(f) = File::open(&p) else { continue };
            match SoundFont::new(&mut BufReader::new(f)) {
                Ok(font) => {
                    let name = p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
                    return Some(SoundBank { font: Arc::new(font), name });
                }
                Err(e) => eprintln!("soundlane-engine: {} is not a SoundFont I can read: {e:?}", p.display()),
            }
        }
        None
    }
}

pub struct Sampled {
    synth: Synthesizer,
    channel: i32,
}

impl Sampled {
    /// drums: the SoundFont's drum bank on MIDI channel 10, program = the kit; else a melodic program on channel 1
    pub fn new(bank: &SoundBank, sr: f32, program: u8, drums: bool) -> Self {
        let mut settings = SynthesizerSettings::new(sr as i32);
        // Soundlane's own reverb and delay are on the tracks' sends: the SoundFont player's would double them
        settings.enable_reverb_and_chorus = false;
        settings.block_size = 64;
        let mut synth = Synthesizer::new(&bank.font, &settings).expect("valid synth settings");
        let channel = if drums { 9 } else { 0 };
        synth.process_midi_message(channel, 0xC0, program as i32, 0);
        Sampled { synth, channel }
    }
}

impl Instrument for Sampled {
    fn note_on(&mut self, key: u8, vel: u8) {
        self.synth.note_on(self.channel, key as i32, vel as i32);
    }
    fn note_off(&mut self, key: u8) {
        self.synth.note_off(self.channel, key as i32);
    }
    fn all_off(&mut self, hard: bool) {
        self.synth.note_off_all(hard);
    }
    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        self.synth.render(l, r);
        // General MIDI sets are mixed quiet, for 16 channels at once: brought up level with Soundlane's synth
        for x in l.iter_mut().chain(r.iter_mut()) {
            *x *= SAMPLED_GAIN;
        }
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
