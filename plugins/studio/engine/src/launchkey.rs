// Novation's Launchkey MK3 (25, 37, 49, 61, 88) as Studio's control surface. Out of the box its Play, Stop and Record
// buttons and its knobs talk to a DAW only in its DAW mode, which the host turns on over the second USB port ("LKMK3 DAW
// In/Out"): Studio does that when it finds one and turns it off again as it quits, so the keyboard is as it was without
// Studio (#5288). Its keys, wheels and Drum-layout pads stay on the first port and are read as any keyboard's.
//
// Every number here is from Novation's "Launchkey [MK3] Programmer's Reference Guide" v1 and was read from a Launchkey
// MK3 25 itself (16.12.2026): the DAW port sends, on channel 16, the knobs as CC 21–28 (in any pot mode), Play 115,
// Stop 116, Record 117, Loop 118, Track ◀ 103 and Track ▶ 102 (127 down, 0 up: the guide's picture has the
// two the other way round); Shift is CC 108 on channel 1; the pads in
// Session layout are notes on channel 1 (top row 96–103, bottom 112–119), in Drum layout on channel 10 (36–51). The
// guide says the Drum layout stays on the keys' port, but once a host has picked it in DAW mode its pads come on this
// one (read from the device).
use crate::midi::{Button, MidiMsg};

/// DAW mode on and off: a note on channel 16, key 12 (the guide's "DAW Mode Control")
pub const DAW_ON: [u8; 3] = [0x9f, 0x0c, 0x7f];
pub const DAW_OFF: [u8; 3] = [0x9f, 0x0c, 0x00];
/// The pads to their Drum layout (CC 3 = 1 on channel 16): DAW mode starts them in Session; in Drum they send General
/// MIDI's drum notes (36–51, channel 10) as in standalone mode
pub const PADS_DRUM: [u8; 3] = [0xbf, 0x03, 0x01];

const STATUS_CC_16: u8 = 0xbf;
const STATUS_CC_1: u8 = 0xb0;
const KNOB_FIRST: u8 = 21;
const PLAY: u8 = 115;
const STOP: u8 = 116;
const RECORD: u8 = 117;
const LOOP: u8 = 118;
const TRACK_LEFT: u8 = 103;
const TRACK_RIGHT: u8 = 102;
const SHIFT: u8 = 108;
/// The Drum layout's notes, which the Session layout's pads play instead (left to right): the pads play the drums in
/// either layout, should the user pick Session on the keyboard
const DRUM_TOP: [u8; 8] = [40, 41, 42, 43, 48, 49, 50, 51];
const DRUM_BOTTOM: [u8; 8] = [36, 37, 38, 39, 44, 45, 46, 47];

/// A Launchkey MK3's DAW port, by its name ("Launchkey MK3 25:Launchkey MK3 25 LKMK3 DAW In 24:1"). Only these get DAW
/// mode: a Launchkey Mini MK3 ("Launchkey Mini MK3 DAW Port") has another layout, and no other device is sent anything.
pub fn is_daw_port(name: &str) -> bool {
    let n = name.to_lowercase();
    n.contains("launchkey mk3") && n.contains("daw")
}

/// Reads one DAW port's messages; it remembers whether Shift is held, as Shift+Play restarts
#[derive(Default)]
pub struct DawPort {
    shift: bool,
}

impl DawPort {
    /// The knobs, buttons and Session pads Studio uses; anything else on this port (the echo of DAW mode, the mode
    /// reports, the other buttons) is left out, and nothing here plays the picked track as a key would
    pub fn parse(&mut self, bytes: &[u8]) -> Option<MidiMsg> {
        match *bytes {
            [STATUS_CC_1, SHIFT, v, ..] => {
                self.shift = v > 0;
                None
            }
            [STATUS_CC_16, cc, value, ..] if (KNOB_FIRST..KNOB_FIRST + 8).contains(&cc) => {
                Some(MidiMsg::Cc { ch: 15, cc, value, knob: Some(cc - KNOB_FIRST) })
            }
            // A button acts as it goes down
            [STATUS_CC_16, _, 0, ..] => None,
            [STATUS_CC_16, cc, _, ..] => Some(MidiMsg::Button(match cc {
                // Studio's loop is drawn on the ruler, so Loop plays from its start (or the song's), as Enter
                PLAY if self.shift => Button::Restart,
                LOOP => Button::Restart,
                PLAY => Button::Play,
                STOP => Button::Stop,
                RECORD => Button::Record,
                TRACK_LEFT => Button::PrevTrack,
                TRACK_RIGHT => Button::NextTrack,
                _ => return None,
            })),
            [0x90, note, vel, ..] => {
                let key = session_pad(note)?;
                Some(if vel == 0 {
                    MidiMsg::NoteOff { ch: 9, key, pad: true }
                } else {
                    MidiMsg::NoteOn { ch: 9, key, vel, pad: true }
                })
            }
            [0x80, note, ..] => Some(MidiMsg::NoteOff { ch: 9, key: session_pad(note)?, pad: true }),
            // The Drum layout's pads, their notes as they are
            [0x99, key, 0, ..] | [0x89, key, ..] => Some(MidiMsg::NoteOff { ch: 9, key, pad: true }),
            [0x99, key, vel, ..] => Some(MidiMsg::NoteOn { ch: 9, key, vel, pad: true }),
            _ => None,
        }
    }
}

/// The drum note a Session-layout pad plays
fn session_pad(note: u8) -> Option<u8> {
    match note {
        96..=103 => Some(DRUM_TOP[(note - 96) as usize]),
        112..=119 => Some(DRUM_BOTTOM[(note - 112) as usize]),
        _ => None,
    }
}

/// Somewhere DAW mode's messages go: a MIDI output, or a test's list
pub trait Link {
    /// Whether it went
    fn send(&mut self, bytes: &[u8]) -> bool;
}

impl Link for midir::MidiOutputConnection {
    fn send(&mut self, bytes: &[u8]) -> bool {
        midir::MidiOutputConnection::send(self, bytes).is_ok()
    }
}

/// The Launchkeys in DAW mode, by their DAW port's name
pub struct Daw<L: Link> {
    links: Vec<(String, L)>,
    /// Studio is quitting: a scan finishing meanwhile mustn't put a Launchkey back in DAW mode
    released: bool,
}

impl<L: Link> Daw<L> {
    pub const fn new() -> Self {
        Daw { links: Vec::new(), released: false }
    }

    /// The inputs there are now: a Launchkey's DAW port that is new is put in DAW mode (`open` gives its output), one
    /// gone is forgotten (unplugged, there is nothing to send to). One whose DAW mode didn't go is tried again next time.
    pub fn sync(&mut self, inputs: &[String], mut open: impl FnMut(&str) -> Option<L>) {
        if self.released {
            return;
        }
        self.links.retain(|(name, _)| inputs.contains(name));
        for name in inputs.iter().filter(|n| is_daw_port(n)) {
            if self.links.iter().any(|(n, _)| n == name) {
                continue;
            }
            if let Some(mut link) = open(name) {
                if link.send(&DAW_ON) {
                    link.send(&PADS_DRUM);
                    self.links.push((name.clone(), link));
                }
            }
        }
    }

    /// Studio is going: every Launchkey back to standalone mode
    pub fn release(&mut self) {
        for (_, link) in self.links.iter_mut() {
            link.send(&DAW_OFF);
        }
        self.links.clear();
        self.released = true;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::rc::Rc;

    const DAW: &str = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 DAW In 24:1";
    const KEYS: &str = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 MIDI In 24:0";

    // What each port was sent, in order
    type Sent = Rc<RefCell<Vec<(String, Vec<u8>)>>>;
    struct Fake(String, Sent);
    impl Link for Fake {
        fn send(&mut self, bytes: &[u8]) -> bool {
            self.1.borrow_mut().push((self.0.clone(), bytes.to_vec()));
            true
        }
    }

    #[test]
    fn daw_mode_goes_only_to_a_launchkey_mk3s_daw_port() {
        let sent: Sent = Rc::default();
        let mut daw = Daw::new();
        let ports: Vec<String> = [
            KEYS,
            DAW,
            "MPK mini 3:MPK mini 3 MIDI 1 20:0",
            "MPKmini2:MPKmini2 MIDI 1 28:0",
            "LPK25 mk2:LPK25 mk2 MIDI 1 32:0",
            "Launchkey Mini MK3:Launchkey Mini MK3 DAW Port 36:1",
            "Launchkey 49:Launchkey 49 InControl 40:1",
        ]
        .map(String::from)
        .to_vec();
        let mut opened = vec![];
        let open = |n: &str, opened: &mut Vec<String>| {
            opened.push(n.to_string());
            Some(Fake(n.to_string(), sent.clone()))
        };
        daw.sync(&ports, |n| open(n, &mut opened));
        assert_eq!(opened, [DAW]);
        let on = vec![(DAW.to_string(), DAW_ON.to_vec()), (DAW.to_string(), PADS_DRUM.to_vec())];
        assert_eq!(*sent.borrow(), on);

        // The next scan sends nothing again
        daw.sync(&ports, |n| open(n, &mut opened));
        assert_eq!(sent.borrow().len(), 2);

        // Quitting: off, to it alone, once; a scan finishing after it puts nothing back in DAW mode
        daw.release();
        daw.release();
        daw.sync(&ports, |n| open(n, &mut opened));
        let mut all = on.clone();
        all.push((DAW.to_string(), DAW_OFF.to_vec()));
        assert_eq!(*sent.borrow(), all);
    }

    #[test]
    fn daw_mode_that_didnt_go_is_tried_again() {
        struct Refuses(Rc<RefCell<u32>>);
        impl Link for Refuses {
            fn send(&mut self, _: &[u8]) -> bool {
                *self.0.borrow_mut() += 1;
                false
            }
        }
        let tries = Rc::new(RefCell::new(0));
        let mut daw = Daw::new();
        daw.sync(&[DAW.to_string()], |_| Some(Refuses(tries.clone())));
        daw.sync(&[DAW.to_string()], |_| Some(Refuses(tries.clone())));
        assert_eq!(*tries.borrow(), 2, "DAW on tried at each scan, nothing more after it failed");
        daw.release();
        assert_eq!(*tries.borrow(), 2, "no off to one never turned on");
    }

    #[test]
    fn an_unplugged_launchkey_is_sent_nothing() {
        let sent: Sent = Rc::default();
        let mut daw = Daw::new();
        let plugged = [DAW.to_string()];
        daw.sync(&plugged, |n| Some(Fake(n.to_string(), sent.clone())));
        daw.sync(&[], |n| Some(Fake(n.to_string(), sent.clone())));
        // Plugged in again: DAW mode anew
        daw.sync(&plugged, |n| Some(Fake(n.to_string(), sent.clone())));
        assert_eq!(sent.borrow().len(), 4);
        assert_eq!(sent.borrow()[2].1, DAW_ON);
        // Unplugged, then Studio quits: no off to a port that has gone
        daw.sync(&[], |n| Some(Fake(n.to_string(), sent.clone())));
        daw.release();
        assert_eq!(sent.borrow().len(), 4, "{:?}", sent.borrow());
    }

    #[test]
    fn the_daw_ports_buttons_knobs_and_pads() {
        let mut p = DawPort::default();
        let mut button = |bytes: &[u8]| match p.parse(bytes) {
            Some(MidiMsg::Button(b)) => Some(b),
            None => None,
            m => panic!("{m:?}"),
        };
        assert_eq!(button(&[0xbf, 115, 127]), Some(Button::Play));
        assert_eq!(button(&[0xbf, 115, 0]), None, "a button let go");
        assert_eq!(button(&[0xbf, 116, 127]), Some(Button::Stop));
        assert_eq!(button(&[0xbf, 117, 127]), Some(Button::Record));
        assert_eq!(button(&[0xbf, 103, 127]), Some(Button::PrevTrack), "◀");
        assert_eq!(button(&[0xbf, 102, 127]), Some(Button::NextTrack), "▶");
        assert_eq!(button(&[0xbf, 118, 127]), Some(Button::Restart), "Loop");
        // Capture MIDI, the scene buttons, the pot and pad mode reports, DAW mode's echo: nothing
        for b in [[0xbf, 74, 127], [0xbf, 104, 127], [0xbf, 9, 3], [0xbf, 3, 2], [0x9f, 12, 127]] {
            assert_eq!(button(&b), None, "{b:?}");
        }
        assert_eq!(button(&[0xb0, 108, 127]), None, "Shift down");
        assert_eq!(button(&[0xbf, 115, 127]), Some(Button::Restart));
        assert_eq!(button(&[0xb0, 108, 0]), None, "Shift up");
        assert_eq!(button(&[0xbf, 115, 127]), Some(Button::Play));

        // The knobs, whatever pot mode the keyboard is in
        for (cc, n) in [(21, 0), (28, 7)] {
            assert!(matches!(p.parse(&[0xbf, cc, 90]), Some(MidiMsg::Cc { knob: Some(k), value: 90, .. }) if k == n));
        }
        assert!(p.parse(&[0xbf, 29, 90]).is_none());

        // Session pads play the drums as the Drum layout's would; other notes on this port play nothing
        assert!(matches!(p.parse(&[0x90, 112, 100]), Some(MidiMsg::NoteOn { ch: 9, key: 36, vel: 100, pad: true })));
        assert!(matches!(p.parse(&[0x90, 103, 100]), Some(MidiMsg::NoteOn { key: 51, pad: true, .. })));
        assert!(matches!(p.parse(&[0x90, 112, 0]), Some(MidiMsg::NoteOff { key: 36, pad: true, .. })));
        assert!(p.parse(&[0x90, 60, 100]).is_none());
        // Drum-layout pads, as the device sends them here once DAW mode picked that layout
        assert!(matches!(p.parse(&[0x99, 40, 112]), Some(MidiMsg::NoteOn { ch: 9, key: 40, vel: 112, pad: true })));
        assert!(matches!(p.parse(&[0x99, 40, 0]), Some(MidiMsg::NoteOff { key: 40, pad: true, .. })));
        assert!(p.parse(&[0xa0, 96, 40]).is_none(), "aftertouch");
    }

    #[test]
    fn only_a_launchkey_mk3s_daw_port_counts() {
        assert!(is_daw_port(DAW));
        assert!(is_daw_port("Launchkey MK3 88:Launchkey MK3 88 LKMK3 DAW In 20:1"));
        assert!(!is_daw_port(KEYS));
        assert!(!is_daw_port("Launchkey Mini MK3:Launchkey Mini MK3 DAW Port 36:1"));
        assert!(!is_daw_port("MPK mini 3:MPK mini 3 MIDI 1 20:0"));
    }
}
