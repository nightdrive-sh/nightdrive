// Native Instruments' Komplete Kontrol A25, A49 and A61 as Studio's control surface (#5416). On Linux their buttons,
// the 4-way knob and the eight knobs' turns come only over NI's own HID interface (/dev/hidraw), never as MIDI: NI's
// DAW port is made by its Windows and Mac service, which Linux hasn't. Studio puts the keyboard in its host mode while
// it is open, where the knobs are endless and report their turns, and the display is Studio's; as it quits, the
// buttons' lights go dark and the keyboard is given back its own mode ("Template 1 / MIDI mode"). Its keys, wheels and
// (without the HID, no permission) its knobs' CC 14–21 stay on its MIDI port and are read as any keyboard's (midi.rs).
//
// Every number here was read from an A49 (17cc:1740) on 18.12.2026 (#5415, which has the whole table): input report
// 0x01 is 30 bytes, sent only on a change. Its bytes 1–5 are 40 button bits, little-endian (1 = down); bytes 6–21 the
// eight knobs, each a 16-bit counter 0–999 that wraps, 8 a step of the encoder, in host mode only; byte 28's low
// nibble the 4-way knob's turn, +1 a click clockwise, wrapping 0–15. Output 0x80 sets the 21 button lights in the
// buttons' order (bits 0–20), 0xa0 the mode, 0xe0 the 128×32 display (a49_display.rs). Here only the device's bytes
// are read and written; a49_hid.rs finds it and runs it.
use crate::midi::{Button, MidiMsg};
use std::io::{self, Write};

pub const VENDOR: u16 = 0x17cc;
/// The A25, A49 and A61, which share the report layout (kontrol-rs and komplementary-kontrol read the same)
pub const PRODUCTS: [u16; 3] = [0x1730, 0x1740, 0x1750];
/// Host mode on: the display is the host's and the knobs report their turns. Off: the keyboard's own MIDI mode again.
pub const HOST_ON: [u8; 3] = [0xa0, 0x03, 0x04];
pub const HOST_OFF: [u8; 3] = [0xa0, 0x07, 0x00];
const LIGHTS: u8 = 0x80;
pub const LEDS: usize = 21;
/// A light's values: bit 0x02 makes it bright, any other non-zero value dim
const DIM: u8 = 0x7c;
const BRIGHT: u8 = 0x7e;
const INPUT: u8 = 0x01;
const INPUT_LEN: usize = 30;

// The buttons' bits (#5415's table); 16 Browser, 17 Plug-in, 18 Track, 1 Scale, 2 Arp, 5 Ideas and 8 Tempo do nothing
// here, and Octave − + (19, 20) stay the keyboard's, which transposes its keys itself. 25–32 are the knobs touched
// (Touch, #5424).
const SHIFT: u32 = 0;
const UNDO: u32 = 3;
const QUANTIZE: u32 = 4;
const LOOP: u32 = 6;
const METRO: u32 = 7;
const PLAY: u32 = 9;
const RECORD: u32 = 10;
const STOP: u32 = 11;
const PRESET_UP: u32 = 12;
const PRESET_DOWN: u32 = 13;
/// ◀ ▶ beside the display
const LEFT: u32 = 14;
const RIGHT: u32 = 15;
/// The 4-way knob tilted, and pressed
const STICK_UP: u32 = 21;
const STICK_LEFT: u32 = 22;
const STICK_RIGHT: u32 = 23;
const STICK_DOWN: u32 = 24;
const STICK_PUSH: u32 = 33;
/// Knob 1 touched; knobs 2–8 the bits after it (#5424)
const TOUCH: u32 = 25;
/// The buttons that do something here, lit dim so the hand finds them
const LIT: [u32; 12] = [SHIFT, UNDO, QUANTIZE, LOOP, METRO, PLAY, RECORD, STOP, PRESET_UP, PRESET_DOWN, LEFT, RIGHT];

/// A knob's counter (0–999) once round is a control's whole range: 125 encoder steps, about a pot's 128
const KNOB_RANGE: i32 = 1000;
/// A change bigger than this between two reports isn't a turn (a report lost, say): it is taken as where the knob is
const KNOB_JUMP: i32 = 100;

/// A counter's change from `old` to `new`, the short way round a wrap of `m`
fn wrapped(new: i32, old: i32, m: i32) -> i32 {
    let d = (new - old).rem_euclid(m);
    if d > m / 2 {
        d - m
    } else {
        d
    }
}

/// What a button pressed does, Shift held or not. Shift is Studio's modifier (the Launchkey's Shift and Capture MIDI
/// in one): in host mode the keyboard keeps nothing of its own for it.
fn button(bit: u32, shift: bool) -> Option<Button> {
    Some(match bit {
        PLAY if shift => Button::Restart,
        PLAY => Button::Play,
        STOP => Button::Stop,
        // Rec punches in and out as the song plays on, and ⇧ Rec stops and counts in as the window's Record does (#5428)
        RECORD if shift => Button::Record,
        RECORD => Button::Punch,
        // Studio's loop is drawn on the ruler, so Loop plays from its start (or the song's), as the Launchkey's does
        LOOP => Button::Restart,
        METRO => Button::Click,
        QUANTIZE if shift => Button::Humanize,
        QUANTIZE => Button::Quantize,
        UNDO if shift => Button::Redo,
        UNDO => Button::Undo,
        // Shift + ◀M S▶: the bottom panel's page before or after (#5426), as the tabs show them; the effect stays the
        // 4-way knob's, turned or tilted with Shift
        LEFT if shift => Button::PrevPage,
        RIGHT if shift => Button::NextPage,
        // ◀ ▶ and the 4-way knob's: the track before or after; with Shift the effect (on the Effects page)
        STICK_LEFT if shift => Button::PrevEffect,
        STICK_RIGHT if shift => Button::NextEffect,
        LEFT | STICK_LEFT => Button::PrevTrack,
        RIGHT | STICK_RIGHT => Button::NextTrack,
        // The synth's row above or below, a drum track's kit, as the Launchkey's ▲ ▼
        PRESET_UP | STICK_UP => Button::RowUp,
        PRESET_DOWN | STICK_DOWN => Button::RowDown,
        // The bottom panel's next page (Sound, Effects, Mixer), as the Launchkey's ▶ by the pads
        STICK_PUSH => Button::NextPage,
        _ => return None,
    })
}

/// Reads the input reports: it remembers the buttons down and the counters, as a report says where they are, not what
/// changed
#[derive(Default)]
pub struct Reader {
    held: u64,
    /// The knobs' counters and the 4-way knob's, not known until a first report: host mode started them at 0 on the
    /// A49, but one put in it again (after an engine that couldn't give it back) keeps where they were (review)
    knobs: Option<[i32; 8]>,
    stick: Option<i32>,
}

impl Reader {
    /// One report's buttons pressed and knobs turned. A knob's turn is a share of the control's range (a step 0.008),
    /// with Shift held the track's mix (Volume, Pan …) as the Launchkey's with Capture MIDI. Turning the 4-way knob
    /// steps the effect on the Effects page and the track elsewhere, as Shift + the 4-way knob tilted does (Recorder.qml).
    pub fn parse(&mut self, r: &[u8]) -> Vec<MidiMsg> {
        let mut out = Vec::new();
        if r.len() < INPUT_LEN || r[0] != INPUT {
            return out;
        }
        let bits = r[1..6].iter().rev().fold(0u64, |a, &b| a << 8 | b as u64);
        let pressed = bits & !self.held;
        let changed = bits ^ self.held;
        self.held = bits;
        let shift = bits >> SHIFT & 1 == 1;
        for bit in (0..40).filter(|b| pressed >> b & 1 == 1) {
            if let Some(b) = button(bit, shift) {
                out.push(MidiMsg::Button(b));
            }
        }
        // A knob touched or let go (#5424), so the window can show what it turns. Shift pressed or let go while one is
        // touched says it again, as the knob then turns the track's mix (or no longer does).
        let shift_changed = changed >> SHIFT & 1 == 1;
        for k in 0..8u32 {
            let bit = TOUCH + k;
            let on = bits >> bit & 1 == 1;
            if changed >> bit & 1 == 1 || (on && shift_changed) {
                out.push(MidiMsg::Touch { knob: k as u8, on, mix: shift });
            }
        }
        let knobs: [i32; 8] = std::array::from_fn(|k| u16::from_le_bytes([r[6 + 2 * k], r[7 + 2 * k]]) as i32);
        if let Some(old) = self.knobs.replace(knobs) {
            for (k, (&v, o)) in knobs.iter().zip(old).enumerate() {
                let d = wrapped(v, o, KNOB_RANGE);
                if d != 0 && d.abs() <= KNOB_JUMP {
                    out.push(MidiMsg::Turn { knob: k as u8, delta: d as f32 / KNOB_RANGE as f32, mix: shift });
                }
            }
        }
        let stick = (r[28] & 0x0f) as i32;
        if let Some(old) = self.stick.replace(stick) {
            let d = wrapped(stick, old, 16);
            let b = if d > 0 { Button::NextEffect } else { Button::PrevEffect };
            out.extend((0..d.abs()).map(|_| MidiMsg::Button(b)));
        }
        out
    }
}

impl Reader {
    /// The keyboard gone (unplugged, dropped): each knob still touched let go, and nothing held any more
    pub fn let_go(&mut self) -> Vec<MidiMsg> {
        let out = (0..8u32)
            .filter(|k| self.held >> (TOUCH + k) & 1 == 1)
            .map(|k| MidiMsg::Touch { knob: k as u8, on: false, mix: false })
            .collect();
        self.held = 0;
        out
    }
}

/// What the keyboard shows: the transport's lights and the display's lines
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Panel {
    pub playing: bool,
    pub recording: bool,
    pub metronome: bool,
    pub lines: Vec<String>,
}

/// The lights report: the buttons Studio uses dim, Play bright while playing, Record while recording, Metro while the
/// metronome is on
pub fn lights(p: &Panel) -> [u8; LEDS + 1] {
    let mut out = [0; LEDS + 1];
    out[0] = LIGHTS;
    for bit in LIT {
        out[1 + bit as usize] = DIM;
    }
    for (bit, on) in [(PLAY, p.playing), (RECORD, p.recording), (METRO, p.metronome)] {
        if on {
            out[1 + bit as usize] = BRIGHT;
        }
    }
    out
}

/// All lights off, as Studio leaves the keyboard
pub fn dark() -> [u8; LEDS + 1] {
    let mut out = [0; LEDS + 1];
    out[0] = LIGHTS;
    out
}

/// A keyboard in host mode: where its reports go (the hidraw file, or a test's list) and what it shows now (None: not
/// known, so all is sent)
pub struct Surface<W: Write> {
    out: W,
    lights: Option<[u8; LEDS + 1]>,
    lines: Option<Vec<String>>,
    halves: [Option<Vec<u8>>; 2],
}

impl<W: Write> Surface<W> {
    /// Host mode on: from here the keyboard is Studio's
    pub fn start(mut out: W) -> io::Result<Self> {
        out.write_all(&HOST_ON)?;
        Ok(Surface { out, lights: None, lines: None, halves: [None, None] })
    }

    /// The lights and display to `p`, writing only what changed; an error (unplugged) for the caller to drop it
    pub fn paint(&mut self, p: &Panel) -> io::Result<()> {
        let l = lights(p);
        if self.lights != Some(l) {
            self.lights = None;
            self.out.write_all(&l)?;
            self.lights = Some(l);
        }
        if self.lines.as_ref() != Some(&p.lines) {
            self.lines = None;
            let fb = crate::a49_display::frame(&p.lines);
            for (half, shown) in self.halves.iter_mut().enumerate() {
                let r = crate::a49_display::report(&fb, half);
                // The other half unchanged isn't sent: the display's reports are 265 bytes, and a knob's name may
                // change many times a second (#5417)
                if shown.as_ref() != Some(&r) {
                    *shown = None;
                    self.out.write_all(&r)?;
                    *shown = Some(r);
                }
            }
            self.lines = Some(p.lines.clone());
        }
        Ok(())
    }

    /// The keyboard given back: lights off, then its own mode, which draws its own display again
    pub fn release(&mut self) {
        let _ = self.out.write_all(&dark());
        let _ = self.out.write_all(&HOST_OFF);
    }
}

#[cfg(test)]
#[path = "a49_test.rs"]
mod tests;
