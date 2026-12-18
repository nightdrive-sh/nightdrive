// MIDI keyboards and pads (an Akai MPK Mini, say): every input there is, connected as it appears and dropped as it
// goes, its messages handed on as MidiMsg. Plugged in while Studio runs, a keyboard works within a couple of seconds.
// A Launchkey MK3 is put in its DAW mode as it comes and out of it as Studio goes (launchkey.rs); a Komplete Kontrol
// A-series keyboard's buttons and knobs come over HID instead (a49.rs), its keys here.
use crate::launchkey::{self, Daw, DawPort};
use midir::{Ignore, MidiInput, MidiInputConnection, MidiOutput, MidiOutputConnection};
use std::collections::HashMap;
use std::sync::mpsc::Sender;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

const RESCAN: Duration = Duration::from_secs(2);
/// General MIDI's drum channel (10, counted from 0): where an MPK Mini's pads play
const PAD_CHANNEL: u8 = 9;
/// Inputs whose channel 10 is their pads, by a word in the port's name: Akai's MPK and MPD, Novation's Launchkey,
/// Arturia's MiniLab, Korg's nanoPAD. Any other keyboard's channel is only a setting of its own (an LPK25's presets
/// pick one), so channel 10 there is keys like any other and plays the picked track (#5283).
const PAD_DEVICES: [&str; 6] = ["MPK", "MPD", "Launchkey", "MiniLab", "nanoPAD", "LPD"];
/// The synth's eight knobs: CC 70–77 (the "sound controllers", an MPK Mini mk3's knobs) from any input
const KNOBS: u8 = 70;
/// Inputs whose knobs send other CCs (eight in a row from the first), by their port's name with only its letters and
/// digits, lowercased: an MPK Mini mk2's CC 1–8, and a Komplete Kontrol A25/A49/A61's CC 14–21 in its MIDI mode, as
/// it is without the HID (a49.rs) and absolute there, so they pick up. Elsewhere CC 1 is a mod wheel and 2–8 breath,
/// foot, volume and the like, so a keyboard playing mustn't turn the synth with them (#5286).
const OTHER_KNOB_DEVICES: [(&str, u8); 3] = [("mpkmini2", 1), ("mpkminimkii", 1), ("kompletekontrola", 14)];

/// A control surface's transport and track buttons (a Launchkey MK3's, launchkey.rs)
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Button {
    Play,
    Stop,
    /// Recording from a stop, after the count-in (Shift + Rec, #5428), as the window's Record and r
    Record,
    /// Recording on or off while the song plays on, from where it is (Rec alone, punch in and out, #5428); from a stop
    /// it starts as Record does
    Punch,
    Restart,
    PrevTrack,
    NextTrack,
    /// The effect before or after on the track's Effects page (Shift + Track ◀ ▶, #5321): its knobs on the hardware's
    PrevEffect,
    NextEffect,
    /// The metronome on or off (#5300)
    Click,
    /// The synth's row above or below, whose knobs the hardware's turn (the Launchkey's ▲ ▼ by the pads, #5364)
    RowUp,
    RowDown,
    /// The bottom panel's next page: Sound, Effects, Mixer and round (the Launchkey's ▶ by the pads, #5374), or the one
    /// before (a Komplete Kontrol A's Shift + ◀M, #5426)
    NextPage,
    PrevPage,
    /// The picked track muted or back, or (with the mix button held) soloed or back: the Launchkey's Stop/Solo/Mute
    Mute,
    Solo,
    /// The picked track's notes (its selected ones) to the grid, half way and then all the way, or (with the mix button
    /// held) a little off it: the Launchkey's Quantise, as q and ⇧Q (#5371)
    Quantize,
    Humanize,
    /// Undo and redo, as ⌘Z and ⌘⇧Z (a Komplete Kontrol A's Undo, with Shift redo, #5416)
    Undo,
    Redo,
}

impl Button {
    /// Its name in the `midi` event (docs/protocol.md)
    pub fn name(self) -> &'static str {
        match self {
            Button::Play => "play",
            Button::Stop => "stop",
            Button::Record => "record",
            Button::Punch => "punch",
            Button::Restart => "restart",
            Button::PrevTrack => "prevTrack",
            Button::NextTrack => "nextTrack",
            Button::PrevEffect => "prevEffect",
            Button::NextEffect => "nextEffect",
            Button::Click => "click",
            Button::RowUp => "rowUp",
            Button::RowDown => "rowDown",
            Button::NextPage => "nextPage",
            Button::PrevPage => "prevPage",
            Button::Mute => "mute",
            Button::Solo => "solo",
            Button::Quantize => "quantize",
            Button::Humanize => "humanize",
            Button::Undo => "undo",
            Button::Redo => "redo",
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub enum MidiMsg {
    /// channel 0–15; `pad`: a pad of a device that has them (its channel 10), else a key
    NoteOn {
        ch: u8,
        key: u8,
        vel: u8,
        pad: bool,
    },
    NoteOff {
        ch: u8,
        key: u8,
        pad: bool,
    },
    /// `knob`: which of the synth's eight knobs it turns (0–7), if it is one of them on this input
    Cc {
        ch: u8,
        cc: u8,
        value: u8,
        knob: Option<u8>,
    },
    /// One of a control surface's eight knobs (0–7) turned while its mix button is held (a Launchkey's Capture MIDI,
    /// #5368): the picked track's volume and pan on knobs 1–2, whatever page is shown
    Mix {
        ch: u8,
        cc: u8,
        value: u8,
        knob: u8,
    },
    /// One of a control surface's eight endless knobs (0–7) turned by `delta`, a share of its control's range (+
    /// clockwise): a Komplete Kontrol A's in host mode (#5416), which need no pick-up. `mix`: its mix button held.
    Turn {
        knob: u8,
        delta: f32,
        mix: bool,
    },
    /// One of a control surface's eight knobs (0–7) touched (`on`) or let go: a Komplete Kontrol A's (#5424), whose
    /// knobs feel a finger. `mix`: its mix button held, so the knob turns the track's mix.
    Touch {
        knob: u8,
        on: bool,
        mix: bool,
    },
    /// The pitch wheel: 0–16383, 8192 its centre (#5372)
    Bend {
        ch: u8,
        value: u16,
    },
    Button(Button),
}

/// A pitch wheel's value (0–16383) in semitones: ±dsp::PITCH_WHEEL_SEMIS at its ends, none at its centre (8192)
pub fn bend_semis(value: u16) -> f32 {
    let d = value.min(16383) as f32 - 8192.0;
    d / if d > 0.0 { 8191.0 } else { 8192.0 } * crate::dsp::PITCH_WHEEL_SEMIS
}

/// The Launchkeys put in DAW mode, so that release() can take them out of it from any thread
static DAW: Mutex<Daw<MidiOutputConnection>> = Mutex::new(Daw::new());

/// Every Launchkey's lights to this picture (lights.rs), sending only what changed
pub fn paint(want: &crate::lights::Surface) {
    if let Ok(mut daw) = DAW.lock() {
        daw.paint(want);
    }
}

/// Studio is quitting: every Launchkey dark and back to its standalone mode, and a Komplete Kontrol A to its MIDI
/// mode. Called before the engine exits.
pub fn release() {
    if let Ok(mut daw) = DAW.lock() {
        daw.release();
    }
    crate::a49_hid::release();
}

/// An output port by its name, for DAW mode's messages
fn open_output(name: &str) -> Option<MidiOutputConnection> {
    let out = MidiOutput::new("nightstudio-out").ok()?;
    let port = out.ports().into_iter().find(|p| out.port_name(p).ok().as_deref() == Some(name))?;
    out.connect(&port, "nightstudio-daw").ok()
}

pub enum MidiEvent {
    /// A message from the input of this number (each connection gets its own)
    Msg(u32, MidiMsg),
    Ports(Vec<String>),
    /// The input of this number has gone (unplugged): its keys still down are let go (serve.rs, #5317)
    Gone(u32),
}

pub fn has_pads(port: &str) -> bool {
    PAD_DEVICES.iter().any(|w| port.to_lowercase().contains(&w.to_lowercase()))
}

/// The first of the eight CCs an input's knobs send, where it isn't CC 70 (OTHER_KNOB_DEVICES)
pub fn other_knobs(port: &str) -> Option<u8> {
    let name: String = port.chars().filter(|c| c.is_ascii_alphanumeric()).collect::<String>().to_lowercase();
    OTHER_KNOB_DEVICES.iter().find(|(w, _)| name.contains(w)).map(|&(_, first)| first)
}

/// Which knob a control change turns, if any; `other`: the first CC of the input's own knobs (other_knobs)
pub fn knob(cc: u8, other: Option<u8>) -> Option<u8> {
    match cc {
        c if (KNOBS..KNOBS + 8).contains(&c) => Some(c - KNOBS),
        c => other.filter(|&f| (f..f.saturating_add(8)).contains(&c)).map(|f| c - f),
    }
}

/// A message from an input; `pads`: whether that input has pads (has_pads), `other`: the first CC of its own knobs (other_knobs). Program changes and the rest
/// are left out: a keyboard's preset button sends a program change, and it mustn't change the track's sound.
pub fn parse(bytes: &[u8], pads: bool, other: Option<u8>) -> Option<MidiMsg> {
    let (&status, rest) = bytes.split_first()?;
    let ch = status & 0x0f;
    let pad = pads && ch == PAD_CHANNEL;
    match (status & 0xf0, rest) {
        (0x90, [key, 0, ..]) => Some(MidiMsg::NoteOff { ch, key: *key, pad }),
        (0x90, [key, vel, ..]) => Some(MidiMsg::NoteOn { ch, key: *key, vel: *vel, pad }),
        (0x80, [key, ..]) => Some(MidiMsg::NoteOff { ch, key: *key, pad }),
        (0xb0, [cc, value, ..]) => Some(MidiMsg::Cc { ch, cc: *cc, value: *value, knob: knob(*cc, other) }),
        (0xe0, [lsb, msb, ..]) => Some(MidiMsg::Bend { ch, value: (*lsb as u16 & 0x7f) | (*msb as u16 & 0x7f) << 7 }),
        _ => None,
    }
}

/// Runs for the life of the engine. Without ALSA's sequencer (a container, say) it gives up quietly: Studio works
/// without a keyboard.
pub fn watch(tx: Sender<MidiEvent>) {
    thread::spawn(move || {
        let mut connections: HashMap<String, (u32, MidiInputConnection<()>)> = HashMap::new();
        let mut next_id = 0u32;
        loop {
            let Ok(probe) = MidiInput::new("nightstudio-probe") else { return };
            let ports = probe.ports();
            let names: Vec<(String, usize)> = ports
                .iter()
                .enumerate()
                .filter_map(|(i, p)| probe.port_name(p).ok().map(|n| (n, i)))
                // The system's loopback and Studio's own ports aren't instruments
                .filter(|(n, _)| !n.contains("Midi Through") && !n.starts_with("nightstudio"))
                .collect();
            let mut gone = Vec::new();
            connections.retain(|name, (id, _)| {
                let here = names.iter().any(|(n, _)| n == name);
                if !here {
                    gone.push(*id);
                }
                here
            });
            let mut changed = !gone.is_empty();
            for id in gone {
                if tx.send(MidiEvent::Gone(id)).is_err() {
                    return;
                }
            }
            for (name, i) in &names {
                if connections.contains_key(name) {
                    continue;
                }
                let Ok(mut input) = MidiInput::new("nightstudio") else { continue };
                input.ignore(Ignore::All);
                let Some(port) = input.ports().get(*i).cloned() else { continue };
                let tx = tx.clone();
                let id = next_id;
                let pads = has_pads(name);
                let other = other_knobs(name);
                // A Launchkey's DAW port has a reader of its own: its notes are pads, never keys
                let mut daw_port = launchkey::is_daw_port(name).then(DawPort::default);
                let port_name = name.clone();
                let conn = input.connect(
                    &port,
                    "nightstudio-in",
                    move |_, bytes, _| {
                        // The user picked another pad layout: its lights are painted anew in it (#5298)
                        if daw_port.is_some() {
                            if let Some(layout) = launchkey::layout_report(bytes) {
                                if let Ok(mut daw) = DAW.lock() {
                                    daw.set_layout(&port_name, layout, std::time::Instant::now());
                                }
                            }
                        }
                        let m = match daw_port.as_mut() {
                            Some(d) => d.parse(bytes),
                            None => parse(bytes, pads, other),
                        };
                        if let Some(m) = m {
                            let _ = tx.send(MidiEvent::Msg(id, m));
                        }
                    },
                    (),
                );
                if let Ok(c) = conn {
                    connections.insert(name.clone(), (id, c));
                    next_id = next_id.wrapping_add(1);
                    changed = true;
                }
            }
            // DAW mode once its input is connected, so the first button pressed is heard
            let present: Vec<String> = connections.keys().cloned().collect();
            if let Ok(mut daw) = DAW.lock() {
                daw.sync(&present, open_output);
            }
            if changed {
                let mut list: Vec<String> = connections.keys().cloned().collect();
                list.sort();
                if tx.send(MidiEvent::Ports(list)).is_err() {
                    return;
                }
            }
            thread::sleep(RESCAN);
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pads_only_on_a_device_that_has_them() {
        assert!(has_pads("MPK mini 3:MPK mini 3 MIDI 1 20:0"));
        assert!(!has_pads("LPK25 mk2:LPK25 mk2 MIDI 1 24:0"));
        let on = |ch: u8, pads| parse(&[0x90 | ch, 60, 100], pads, None);
        assert!(matches!(on(9, true), Some(MidiMsg::NoteOn { pad: true, .. })));
        for ch in [0, 1, 9, 15] {
            assert!(matches!(on(ch, false), Some(MidiMsg::NoteOn { pad: false, key: 60, vel: 100, .. })));
        }
        assert!(matches!(parse(&[0x99, 60, 0], true, None), Some(MidiMsg::NoteOff { pad: true, .. })));
    }

    #[test]
    fn program_change_is_left_out() {
        assert!(parse(&[0xc0, 5], false, None).is_none());
        assert!(parse(&[0xc9, 5], true, None).is_none());
    }

    #[test]
    fn the_pitch_wheel_is_read_in_semitones() {
        let bend = |lsb: u8, msb: u8| match parse(&[0xe3, lsb, msb], false, None) {
            Some(MidiMsg::Bend { ch: 3, value }) => bend_semis(value),
            m => panic!("{m:?}"),
        };
        assert_eq!(bend(0, 64), 0.0, "the centre bends nothing");
        assert_eq!(bend(127, 127), 2.0);
        assert_eq!(bend(0, 0), -2.0);
        assert!((bend(0, 96) - 1.0).abs() < 0.001, "half way up, a semitone");
    }

    #[test]
    fn a_mod_wheel_turns_no_knob() {
        let lpk = "LPK25 mk2:LPK25 mk2 MIDI 1 24:0";
        let mk3 = "MPK mini 3:MPK mini 3 MIDI 1 20:0";
        let mk2 = "MPKmini2:MPKmini2 MIDI 1 20:0";
        assert!(other_knobs(lpk).is_none() && other_knobs(mk3).is_none());
        assert_eq!(other_knobs(mk2), Some(1));
        assert_eq!(other_knobs("MPK Mini Mk II:MPK Mini Mk II MIDI 1 28:0"), Some(1));
        let turn = |cc: u8, port: &str| match parse(&[0xb0, cc, 64], has_pads(port), other_knobs(port)) {
            Some(MidiMsg::Cc { knob, value: 64, .. }) => knob,
            m => panic!("{m:?}"),
        };
        // A mod wheel (CC 1) and CC 2–8 on a keyboard without knobs there, and on an mk3, whose knobs are 70–77
        for port in [lpk, mk3] {
            assert_eq!(turn(1, port), None);
            assert_eq!(turn(8, port), None);
            assert_eq!(turn(70, port), Some(0));
            assert_eq!(turn(77, port), Some(7));
        }
        assert_eq!(turn(1, mk2), Some(0));
        assert_eq!(turn(8, mk2), Some(7));
        assert_eq!(turn(9, mk2), None);
        assert_eq!(turn(78, mk2), None);
        // A Komplete Kontrol A49 without its HID (#5416): CC 14–21 in its MIDI mode, its mod wheel CC 1 as ever
        let a49 = "KOMPLETE KONTROL A49:KOMPLETE KONTROL A49 MIDI 1 24:0";
        assert!(!has_pads(a49));
        assert_eq!(turn(14, a49), Some(0));
        assert_eq!(turn(21, a49), Some(7));
        assert_eq!(turn(1, a49), None);
        assert_eq!(turn(22, a49), None);
        assert_eq!(turn(13, a49), None);
        assert_eq!(turn(14, mk3), None, "CC 14 is no knob on another keyboard");
    }
}
