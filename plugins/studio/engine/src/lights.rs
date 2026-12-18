// What a Launchkey MK3's lights show while Studio has it in DAW mode (#5298): its 16 pads dim in the theme's accent,
// each bright while it is held or while the drum track plays its note, and the ▶ (Scene Launch) button green while
// playing and pulsing red while recording. Here only the picture is worked out; launchkey.rs turns it into the
// device's messages and sends what changed.
//
// The device takes no RGB, only an index into its 128-colour palette (the programmer's reference, "Colour palette"):
// from 4 to 59 it is fourteen hues, four each, a pastel, the full colour and two darker ones. The accent is matched to
// the nearest hue, and white for a grey one.
use crate::project::{Project, Track};
use std::collections::HashMap;
use std::time::{Duration, Instant};

/// The pads' notes in the Drum layout, General MIDI's 36–51 (the lower left pad first)
pub const FIRST_PAD: u8 = 36;
pub const PADS: usize = 16;
/// How long a pad stays bright for a note the song plays
const FLASH: Duration = Duration::from_millis(120);

/// Palette indices for the ▶ button (green 21, red 5) and the whites (3 full, 117 a dim grey)
const GREEN: u8 = 21;
const RED: u8 = 5;
const WHITE: u8 = 3;
const GREY: u8 = 117;
/// Each hue's family in the palette, by the hue of its full colour (degrees) and its first index: the pastel is the
/// first, the full colour the next, and the one after it about a third as bright
const HUES: [(f32, u8); 14] = [
    (0.0, 4),
    (20.0, 8),
    (60.0, 12),
    (100.0, 16),
    (120.0, 20),
    (126.0, 24),
    (140.0, 28),
    (156.0, 32),
    (200.0, 36),
    (220.0, 40),
    (240.0, 44),
    (260.0, 48),
    (300.0, 52),
    (340.0, 56),
];

/// The ▶ button's light
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Scene {
    Off,
    Steady(u8),
    Pulse(u8),
}

/// The whole picture: each pad's palette colour (0 off) by its drum note's place from 36, and the ▶ button's
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Surface {
    pub pads: [u8; PADS],
    pub scene: Scene,
}

impl Surface {
    /// All dark, as Studio leaves the device before taking it out of DAW mode
    pub const OFF: Surface = Surface { pads: [0; PADS], scene: Scene::Off };
}

/// The accent's (rest, hit) palette colours: the hue's darker one and its pastel, which looks the brightest
pub fn colours(r: u8, g: u8, b: u8) -> (u8, u8) {
    let (r, g, b) = (r as f32 / 255.0, g as f32 / 255.0, b as f32 / 255.0);
    let max = r.max(g).max(b);
    let min = r.min(g).min(b);
    let d = max - min;
    // A grey accent (or one so dark it has no hue to speak of) is white on the pads
    if max <= 0.0 || d / max < 0.15 {
        return (GREY, WHITE);
    }
    let hue = if max == r {
        60.0 * ((g - b) / d).rem_euclid(6.0)
    } else if max == g {
        60.0 * ((b - r) / d + 2.0)
    } else {
        60.0 * ((r - g) / d + 4.0)
    };
    let dist = |h: f32| {
        let x = (hue - h).abs();
        x.min(360.0 - x)
    };
    let base = HUES.iter().min_by(|a, b| dist(a.0).total_cmp(&dist(b.0))).map(|h| h.1).unwrap_or(48);
    (base + 2, base)
}

/// "#rrggbb" (or "#aarrggbb", as QML writes a colour with alpha) to its three bytes
pub fn parse_hex(s: &str) -> Option<(u8, u8, u8)> {
    let h = s.strip_prefix('#')?;
    let h = match h.len() {
        6 => h,
        8 => &h[2..],
        _ => return None,
    };
    let byte = |i: usize| u8::from_str_radix(h.get(i..i + 2)?, 16).ok();
    Some((byte(0)?, byte(2)?, byte(4)?))
}

/// The state behind the picture: the accent, which pads are held or flashing, and the transport
pub struct Lights {
    rest: u8,
    hit: u8,
    held: [bool; PADS],
    flash: [Option<Instant>; PADS],
    pub playing: bool,
    pub recording: bool,
    /// A Komplete Kontrol A's Metro light (#5416), and its display's lines, which the window words
    pub metronome: bool,
    pub display: Vec<String>,
}

impl Default for Lights {
    fn default() -> Self {
        // Nightdrive's default accent (Theme.qml), until the window says which it is
        let (rest, hit) = colours(0xe0, 0xbf, 0xf2);
        Lights {
            rest,
            hit,
            held: [false; PADS],
            flash: [None; PADS],
            playing: false,
            recording: false,
            metronome: false,
            display: Vec::new(),
        }
    }
}

fn pad(key: u8) -> Option<usize> {
    let i = key.checked_sub(FIRST_PAD)? as usize;
    (i < PADS).then_some(i)
}

impl Lights {
    pub fn set_accent(&mut self, (r, g, b): (u8, u8, u8)) {
        (self.rest, self.hit) = colours(r, g, b);
    }

    /// A pad (any device's: its drum note) going down or up
    pub fn press(&mut self, key: u8, down: bool) {
        if let Some(i) = pad(key) {
            self.held[i] = down;
        }
    }

    /// The song played this drum note
    pub fn flash(&mut self, key: u8, now: Instant) {
        if let Some(i) = pad(key) {
            self.flash[i] = Some(now + FLASH);
        }
    }

    pub fn surface(&self, now: Instant) -> Surface {
        let mut pads = [self.rest; PADS];
        for (i, p) in pads.iter_mut().enumerate() {
            if self.held[i] || self.flash[i].is_some_and(|until| now < until) {
                *p = self.hit;
            }
        }
        let scene = if self.recording {
            Scene::Pulse(RED)
        } else if self.playing {
            Scene::Steady(GREEN)
        } else {
            Scene::Off
        };
        Surface { pads, scene }
    }

    /// What a Komplete Kontrol A shows (a49.rs): its transport's lights and the display's lines
    pub fn panel(&self) -> crate::a49::Panel {
        crate::a49::Panel {
            playing: self.playing,
            recording: self.recording,
            metronome: self.metronome,
            lines: self.display.clone(),
        }
    }
}

/// A track's notes (beat, key), muted, soloed
type Heard = (Vec<(f64, u8)>, bool, bool);

/// The song as the lights need it: each track's notes (beat, key), whether it is heard (mute, solo) and the tempo
#[derive(Default)]
pub struct Song {
    tracks: HashMap<u32, Heard>,
    pub tempo: f64,
}

impl Song {
    pub fn set_project(&mut self, p: &Project) {
        self.tempo = p.tempo;
        self.tracks.clear();
        for t in &p.tracks {
            self.set_track(t);
        }
    }

    pub fn set_track(&mut self, t: &Track) {
        let notes = t.notes.iter().map(|n| (n.t, n.key)).collect();
        self.tracks.insert(t.id, (notes, t.mute, t.solo));
    }

    /// Its mute and solo, its notes kept (a track sent without them, #5324)
    pub fn set_mix(&mut self, t: &Track) {
        let e = self.tracks.entry(t.id).or_insert_with(|| (Vec::new(), false, false));
        (e.1, e.2) = (t.mute, t.solo);
    }

    /// A track's notes, none while it is muted or another track is soloed: a pad lights for what is heard
    pub fn heard(&self, id: u32) -> &[(f64, u8)] {
        let soloed = self.tracks.values().any(|t| t.2);
        match self.tracks.get(&id) {
            Some((notes, mute, solo)) if !mute && (*solo || !soloed) => notes,
            _ => &[],
        }
    }
}

/// The drum notes (beat, key) the song played between two play positions, `from` left out and `to` in. A position
/// that went back (the loop came round, or a jump) counts the last moment before it and the first after it, `span`
/// beats each, so the loop's first and last hits still light. One that jumped ahead (a click on the ruler) played
/// nothing between: only its first moment counts.
pub fn played(notes: &[(f64, u8)], from: f64, to: f64, span: f64) -> Vec<u8> {
    let within = |a: f64, b: f64| notes.iter().filter(move |(t, _)| *t > a && *t <= b).map(|n| n.1);
    if to - from > 2.0 * span {
        within(to - span, to).collect()
    } else if to >= from {
        within(from, to).collect()
    } else {
        within(from, from + span).chain(within(to - span, to)).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_accent_picks_its_hue_in_the_palette() {
        // Nightdrive's lavender: the purple family (48), dim 50, bright its pastel 48
        assert_eq!(colours(0xe0, 0xbf, 0xf2), (50, 48));
        assert_eq!(colours(255, 0, 0), (6, 4));
        assert_eq!(colours(250, 10, 30), (6, 4), "a red just short of 360°");
        assert_eq!(colours(0x40, 0xa0, 0xff), (38, 36), "sky blue");
        assert_eq!(colours(200, 200, 200), (GREY, WHITE));
        assert_eq!(colours(0, 0, 0), (GREY, WHITE));
        assert_eq!(parse_hex("#e0bff2"), Some((0xe0, 0xbf, 0xf2)));
        assert_eq!(parse_hex("#ffe0bff2"), Some((0xe0, 0xbf, 0xf2)));
        assert_eq!(parse_hex("e0bff2"), None);
        assert_eq!(parse_hex("#e0bf"), None);
    }

    #[test]
    fn a_pad_is_bright_while_held_or_just_played() {
        let mut l = Lights::default();
        let t = Instant::now();
        assert_eq!(l.surface(t).pads, [50; PADS]);
        l.press(36, true);
        l.flash(51, t);
        l.press(60, true); // a key, not a pad: nothing
        let s = l.surface(t);
        assert_eq!((s.pads[0], s.pads[15], s.pads[1]), (48, 48, 50));
        let later = l.surface(t + FLASH);
        assert_eq!((later.pads[0], later.pads[15]), (48, 50), "held stays, the song's flash goes");
        l.press(36, false);
        assert_eq!(l.surface(t + FLASH).pads, [50; PADS]);
    }

    #[test]
    fn the_scene_button_shows_play_and_record() {
        let mut l = Lights::default();
        let t = Instant::now();
        assert_eq!(l.surface(t).scene, Scene::Off);
        l.playing = true;
        assert_eq!(l.surface(t).scene, Scene::Steady(GREEN));
        l.recording = true;
        assert_eq!(l.surface(t).scene, Scene::Pulse(RED));
    }

    #[test]
    fn the_songs_hits_between_two_positions() {
        let notes = [(0.0, 36), (1.0, 38), (3.75, 42), (4.0, 36)];
        assert_eq!(played(&notes, 0.9, 1.0, 0.1), [38]);
        assert_eq!(played(&notes, 1.0, 1.1, 0.1), Vec::<u8>::new(), "not twice");
        // The loop (0–4) came round: its last hit and its first
        assert_eq!(played(&notes, 3.7, 0.02, 0.1), [42, 36]);
        // A jump ahead from 0.5 to 3.8: not the snare at 1 passed over
        assert_eq!(played(&notes, 0.5, 3.8, 0.1), [42]);
    }

    #[test]
    fn a_silent_track_lights_nothing() {
        let note = |t, key| crate::project::Note { t, len: 0.25, key, vel: 100, fx: 0 };
        let drums = Track { id: 1, notes: vec![note(0.0, 36)], ..Track::default() };
        let synth = Track { id: 2, notes: vec![note(0.0, 60)], ..Track::default() };
        let mut song = Song::default();
        song.set_project(&Project { tempo: 120.0, tracks: vec![drums.clone(), synth.clone()], ..Project::default() });
        assert_eq!(song.heard(1), [(0.0, 36)]);
        song.set_track(&Track { mute: true, ..drums.clone() });
        assert!(song.heard(1).is_empty(), "muted");
        song.set_track(&drums);
        song.set_track(&Track { solo: true, ..synth });
        assert!(song.heard(1).is_empty(), "another soloed");
        assert!(song.heard(9).is_empty(), "no such track");
    }
}
