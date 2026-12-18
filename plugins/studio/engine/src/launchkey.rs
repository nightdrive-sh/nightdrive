// Novation's Launchkey MK3 (25, 37, 49, 61, 88) as Studio's control surface. Out of the box its Play, Stop and Record
// buttons and its knobs talk to a DAW only in its DAW mode, which the host turns on over the second USB port ("LKMK3 DAW
// In/Out"): Studio does that when it finds one and turns it off again as it quits, so the keyboard is as it was without
// Studio (#5288). Its keys, wheels and Drum-layout pads stay on the first port and are read as any keyboard's.
//
// Every number here is from Novation's "Launchkey [MK3] Programmer's Reference Guide" v1 and was read from a Launchkey
// MK3 25 itself (16.12.2026): the DAW port sends, on channel 16, the knobs as CC 21–28 (in any pot mode), Play 115,
// Stop 116, Record 117, Loop 118, Track ◀ 103 and Track ▶ 102 (127 down, 0 up: the guide's picture has the
// two the other way round), Capture MIDI 74, ▶ by the pads (Scene Launch) 104 and Stop/Solo/Mute 105 (both on channel
// 1); Shift is CC 108 on channel 1; the pads in
// Session layout are notes on channel 1 (top row 96–103, bottom 112–119), in Drum layout on channel 10 (36–51). The
// guide says the Drum layout stays on the keys' port, but once a host has picked it in DAW mode its pads come on this
// one (read from the device).
//
// The pads' and ▶'s lights (#5298) are the host's in DAW mode: a pad's colour is a note on this port, its velocity an
// index into the device's palette (lights.rs). In the Drum layout that is its drum note on channel 10 (steady), in the
// Session layout its Session note on channel 1; the ▶ (Scene Launch, CC 104) takes a CC on channel 1 (steady) or 3
// (pulsing). Play, Stop, Record and Loop have no light on any MK3 (the guide's list), so ▶ shows play and record.
use crate::lights::{Scene, Surface, FIRST_PAD, PADS};
use crate::midi::{Button, MidiMsg};
use std::time::{Duration, Instant};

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
/// Capture MIDI, held as a modifier (#5368): knobs 1–2 turned meanwhile are the picked track's volume and pan on any
/// page. Not Shift: with Shift held a Launchkey keeps its knobs for its own arpeggiator and sends nothing
/// (read from a 25), while with Capture MIDI held they send as ever.
const CAPTURE: u8 = 74;
/// Click, the metronome on or off (#5300): its own button on the 49, 61 and 88, a Shift function on the 25 and 37.
/// The guide's function buttons are Capture MIDI 74 (read from a 25), Quantise 75, Click 76 and Undo 77; Click wasn't
/// read from the device yet (the task's step). Studio sends it no light: the window's button shows the state.
const CLICK: u8 = 76;
/// Quantise (#5371): the picked track's notes (its selected ones) to the grid as q does, with Capture MIDI held
/// humanized as ⇧Q. The guide's number; not read from a device yet (the task's step).
const QUANTISE: u8 = 75;
/// ▶ beside the pads (Scene Launch): the bottom panel's next page (Sound, Effects, Mixer), while its light shows play and
/// record (Play has none). It comes on channel 1; on channel 16 the same number is ▲'s second message (ARROW_UP), never
/// a ▶: read so, ▲ played and stopped in turn (#5374)
const SCENE: u8 = 104;
/// The pads' layout, reported by the device as it changes (and set by Studio: PADS_DRUM)
const PAD_MODE: u8 = 3;
/// How long after DAW mode came on a report of another layout is the device's own start (DAW mode starts in Session)
/// rather than the user's pick: Studio puts it back in Drum then, or it would paint the Session notes on Drum pads
const SETTLE: Duration = Duration::from_millis(1500);
const TRACK_LEFT: u8 = 103;
const TRACK_RIGHT: u8 = 102;
/// ▲ and ▼ by the pads (the guide's "Up/Down arrows"): the synth's row above or below (#5364), which nothing else in
/// Studio uses. Read from a 25 (17.12.2026): each sends two messages at once on channel 16, ▲ CC 106 and 104, ▼ 107 and
/// 105. The second pair is left out: taken for ▶, it made ▲ play and stop in turn (#5374).
const ARROW_UP: u8 = 106;
const ARROW_DOWN: u8 = 107;
/// Stop/Solo/Mute below ▶, on channel 1: the picked track muted or back, with Capture MIDI held soloed or back (#5374;
/// with Shift the device keeps it, read from a 25)
const STOP_SOLO_MUTE: u8 = 105;
const ARROW_TWIN_UP: u8 = 104;
const ARROW_TWIN_DOWN: u8 = 105;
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

/// Reads one DAW port's messages; it remembers whether Shift is held, as Shift+Play restarts, and Capture MIDI, as its
/// knobs are the track's mix then
#[derive(Default)]
pub struct DawPort {
    shift: bool,
    capture: bool,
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
            [STATUS_CC_1, SCENE, v, ..] => (v > 0).then_some(MidiMsg::Button(Button::NextPage)),
            [STATUS_CC_1, STOP_SOLO_MUTE, v, ..] => {
                (v > 0).then_some(MidiMsg::Button(if self.capture { Button::Solo } else { Button::Mute }))
            }
            [STATUS_CC_16, CAPTURE, v, ..] => {
                self.capture = v > 0;
                None
            }
            [STATUS_CC_16, cc, value, ..] if (KNOB_FIRST..KNOB_FIRST + 8).contains(&cc) => {
                let knob = cc - KNOB_FIRST;
                Some(if self.capture {
                    MidiMsg::Mix { ch: 15, cc, value, knob }
                } else {
                    MidiMsg::Cc { ch: 15, cc, value, knob: Some(knob) }
                })
            }
            // A button acts as it goes down
            [STATUS_CC_16, _, 0, ..] => None,
            // ▲ and ▼'s second messages (#5374)
            [STATUS_CC_16, ARROW_TWIN_UP | ARROW_TWIN_DOWN, ..] => None,
            [STATUS_CC_16, cc, _, ..] => Some(MidiMsg::Button(match cc {
                // Studio's loop is drawn on the ruler, so Loop plays from its start (or the song's), as Enter
                PLAY if self.shift => Button::Restart,
                LOOP => Button::Restart,
                PLAY => Button::Play,
                STOP => Button::Stop,
                CLICK => Button::Click,
                QUANTISE if self.capture => Button::Humanize,
                QUANTISE => Button::Quantize,
                // Record punches in and out as the song plays on, ⇧ Record counts in as the window's does (#5428)
                RECORD if self.shift => Button::Record,
                RECORD => Button::Punch,
                // With Shift: the effect before or after, whose knobs the hardware's turn on the Effects page (#5321)
                TRACK_LEFT if self.shift => Button::PrevEffect,
                TRACK_RIGHT if self.shift => Button::NextEffect,
                TRACK_LEFT => Button::PrevTrack,
                TRACK_RIGHT => Button::NextTrack,
                ARROW_UP => Button::RowUp,
                ARROW_DOWN => Button::RowDown,
                // In the window's log, so a button that does nothing can be told by its number (Click on a 25, #5300)
                _ => {
                    eprintln!("nightstudio-engine: Launchkey button CC {cc} does nothing in Studio");
                    return None;
                }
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

/// The pads' layouts Studio lights; in any other (chords, a custom mode) the device keeps them
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Layout {
    Drum,
    Session,
}

/// A message that reports the pads' layout (the user picked another with Shift): Some(None) for one Studio doesn't light
pub fn layout_report(bytes: &[u8]) -> Option<Option<Layout>> {
    match *bytes {
        [STATUS_CC_16, PAD_MODE, v, ..] => Some(match v {
            1 => Some(Layout::Drum),
            2 => Some(Layout::Session),
            _ => None,
        }),
        _ => None,
    }
}

/// The message that gives a pad (its place from the drum note 36) its colour in a layout
fn pad_colour(layout: Layout, i: usize, colour: u8) -> [u8; 3] {
    let key = FIRST_PAD + i as u8;
    match layout {
        Layout::Drum => [0x99, key, colour],
        Layout::Session => [0x90, session_note(key).unwrap_or(key), colour],
    }
}

/// ▶'s light: a CC on channel 1 sets it steady (0 off, which also ends a pulse), on channel 3 pulsing
fn scene_colour(scene: Scene) -> [u8; 3] {
    match scene {
        Scene::Off => [STATUS_CC_1, SCENE, 0],
        Scene::Steady(c) => [STATUS_CC_1, SCENE, c],
        Scene::Pulse(c) => [STATUS_CC_1 | 2, SCENE, c],
    }
}

/// The messages that change what is shown (`shown`, None when it isn't known) into `want`
fn changes(layout: Layout, shown: Option<&Surface>, want: &Surface) -> Vec<[u8; 3]> {
    let mut out = Vec::new();
    for i in 0..PADS {
        if shown.map(|s| s.pads[i]) != Some(want.pads[i]) {
            out.push(pad_colour(layout, i, want.pads[i]));
        }
    }
    if shown.map(|s| s.scene) != Some(want.scene) {
        out.push(scene_colour(want.scene));
    }
    out
}

/// The Session-layout pad that plays a drum note (session_pad's other way)
fn session_note(key: u8) -> Option<u8> {
    let at = |row: &[u8; 8], first: u8| row.iter().position(|&k| k == key).map(|i| first + i as u8);
    at(&DRUM_TOP, 96).or_else(|| at(&DRUM_BOTTOM, 112))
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

/// A Launchkey in DAW mode: its DAW port, the pads' layout and what its lights show now (None: not known, as after
/// DAW mode came on or the layout changed, so all is sent)
pub struct Device<L: Link> {
    name: String,
    link: L,
    layout: Option<Layout>,
    shown: Option<Surface>,
    since: Instant,
}

/// The Launchkeys in DAW mode, by their DAW port's name
pub struct Daw<L: Link> {
    links: Vec<Device<L>>,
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
        self.links.retain(|d| inputs.contains(&d.name));
        for name in inputs.iter().filter(|n| is_daw_port(n)) {
            if self.links.iter().any(|d| &d.name == name) {
                continue;
            }
            if let Some(mut link) = open(name) {
                if link.send(&DAW_ON) {
                    link.send(&PADS_DRUM);
                    self.links.push(Device {
                        name: name.clone(),
                        link,
                        layout: Some(Layout::Drum),
                        shown: None,
                        since: Instant::now(),
                    });
                }
            }
        }
    }

    /// The user picked another layout on the keyboard: its pads are lit anew in it, or left to it
    pub fn set_layout(&mut self, name: &str, layout: Option<Layout>, now: Instant) {
        for d in self.links.iter_mut().filter(|d| d.name == name) {
            d.shown = None;
            if layout != Some(Layout::Drum) && now.duration_since(d.since) < SETTLE {
                // A report from DAW mode's start, which may come after Studio picked Drum: Drum again
                d.link.send(&PADS_DRUM);
                d.layout = Some(Layout::Drum);
            } else {
                d.layout = layout;
            }
        }
    }

    /// Every Launchkey's lights to `want`, sending only what changed
    pub fn paint(&mut self, want: &Surface) {
        for d in self.links.iter_mut() {
            let Some(layout) = d.layout else { continue };
            let mut ok = true;
            for m in changes(layout, d.shown.as_ref(), want) {
                ok &= d.link.send(&m);
            }
            // One that didn't go is sent again whole next time
            d.shown = ok.then_some(*want);
        }
    }

    /// Studio is going: every Launchkey dark, then back to standalone mode, where it lights its pads itself
    pub fn release(&mut self) {
        self.paint(&Surface::OFF);
        for d in self.links.iter_mut() {
            d.link.send(&DAW_OFF);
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

        // Quitting: its lights dark and DAW off, to it alone, once; a scan finishing after it puts nothing back in DAW mode
        daw.release();
        daw.release();
        daw.sync(&ports, |n| open(n, &mut opened));
        let mut all = on.clone();
        all.extend((36..52).map(|k| (DAW.to_string(), vec![0x99, k, 0])));
        all.push((DAW.to_string(), vec![0xb0, 104, 0]));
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
        assert_eq!(button(&[0xbf, 117, 127]), Some(Button::Punch));
        assert_eq!(button(&[0xbf, 103, 127]), Some(Button::PrevTrack), "◀");
        assert_eq!(button(&[0xbf, 102, 127]), Some(Button::NextTrack), "▶");
        assert_eq!(button(&[0xbf, 118, 127]), Some(Button::Restart), "Loop");
        assert_eq!(button(&[0xb0, 104, 127]), Some(Button::NextPage), "▶ beside the pads, on channel 1");
        assert_eq!(button(&[0xb0, 104, 0]), None, "▶ let go");
        assert_eq!(button(&[0xbf, 76, 127]), Some(Button::Click), "Click");
        assert_eq!(button(&[0xbf, 76, 0]), None, "Click let go");
        // ▼'s twin, the pot and pad mode reports, DAW mode's echo: nothing
        for b in [[0xbf, 105, 127], [0xbf, 9, 3], [0xbf, 3, 2], [0x9f, 12, 127]] {
            assert_eq!(button(&b), None, "{b:?}");
        }
        assert_eq!(button(&[0xb0, 108, 127]), None, "Shift down");
        assert_eq!(button(&[0xbf, 115, 127]), Some(Button::Restart));
        assert_eq!(button(&[0xbf, 103, 127]), Some(Button::PrevEffect), "Shift ◀");
        assert_eq!(button(&[0xbf, 106, 127]), Some(Button::RowUp), "▲ by the pads");
        assert_eq!(button(&[0xbf, 107, 127]), Some(Button::RowDown), "▼ by the pads");
        assert_eq!(button(&[0xbf, 102, 127]), Some(Button::NextEffect), "Shift ▶");
        assert_eq!(button(&[0xbf, 117, 127]), Some(Button::Record), "Shift Record");
        assert_eq!(button(&[0xb0, 108, 0]), None, "Shift up");
        assert_eq!(button(&[0xbf, 115, 127]), Some(Button::Play));

        // The knobs, whatever pot mode the keyboard is in
        for (cc, n) in [(21, 0), (28, 7)] {
            assert!(matches!(p.parse(&[0xbf, cc, 90]), Some(MidiMsg::Cc { knob: Some(k), value: 90, .. }) if k == n));
        }
        assert!(p.parse(&[0xbf, 29, 90]).is_none());

        // With Capture MIDI held (#5368, as a 25 sends it): the knobs are the track's mix, and Capture alone does nothing
        assert!(p.parse(&[0xbf, 74, 127]).is_none());
        assert!(matches!(p.parse(&[0xbf, 22, 66]), Some(MidiMsg::Mix { ch: 15, cc: 22, knob: 1, value: 66 })));
        assert!(p.parse(&[0xbf, 74, 0]).is_none());
        assert!(matches!(p.parse(&[0xbf, 22, 67]), Some(MidiMsg::Cc { knob: Some(1), .. })));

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

    // The lights (#5298): a held pad, play and record, in both layouts, only what changed and only to the Launchkey
    // ▲ ▼ ▶ and Stop/Solo/Mute as a Launchkey MK3 25 sent them (17.12.2026): ▲ and ▼ two messages each, at once. ▲'s
    // second (CC 104 on channel 16) was taken for ▶ and played and stopped in turn (#5374).
    #[test]
    fn the_arrows_twin_messages_touch_no_transport() {
        let mut p = DawPort::default();
        let mut buttons = |log: &[[u8; 3]]| log.iter().filter_map(|b| p.parse(b)).collect::<Vec<_>>();
        let names = |ms: Vec<MidiMsg>| ms.iter().map(|m| match m {
            MidiMsg::Button(b) => *b,
            m => panic!("{m:?}"),
        }).collect::<Vec<_>>();
        let up = [[0xbf, 0x6a, 0x7f], [0xbf, 0x68, 0x7f], [0xbf, 0x6a, 0x00], [0xbf, 0x68, 0x00]];
        let down = [[0xbf, 0x6b, 0x7f], [0xbf, 0x69, 0x7f], [0xbf, 0x6b, 0x00], [0xbf, 0x69, 0x00]];
        for _ in 0..3 {
            assert_eq!(names(buttons(&up)), [Button::RowUp], "▲ pages and nothing else");
            assert_eq!(names(buttons(&down)), [Button::RowDown], "▼ pages and nothing else");
        }
        let scene = [[0xb0, 0x68, 0x7f], [0xb0, 0x68, 0x00]];
        assert_eq!(names(buttons(&scene)), [Button::NextPage], "▶ beside the pads");
        // Stop/Solo/Mute mutes, and with Capture MIDI held solos (as logged: Capture down, the button, Capture up)
        let stop_solo_mute = [[0xb0, 0x69, 0x7f], [0xb0, 0x69, 0x00]];
        assert_eq!(names(buttons(&stop_solo_mute)), [Button::Mute]);
        let with_capture = [[0xbf, 0x4a, 0x7f], [0xb0, 0x69, 0x7f], [0xb0, 0x69, 0x00], [0xbf, 0x4a, 0x00]];
        assert_eq!(names(buttons(&with_capture)), [Button::Solo]);
        assert_eq!(names(buttons(&stop_solo_mute)), [Button::Mute], "Capture let go");
        // Quantise quantizes, and with Capture MIDI held humanizes (#5371)
        let quantise = [[0xbf, 0x4b, 0x7f], [0xbf, 0x4b, 0x00]];
        assert_eq!(names(buttons(&quantise)), [Button::Quantize]);
        let with_capture = [[0xbf, 0x4a, 0x7f], [0xbf, 0x4b, 0x7f], [0xbf, 0x4b, 0x00], [0xbf, 0x4a, 0x00]];
        assert_eq!(names(buttons(&with_capture)), [Button::Humanize]);
        assert_eq!(names(buttons(&quantise)), [Button::Quantize], "Capture let go");
    }

    #[test]
    fn the_lights_for_a_hit_pad_and_play() {
        use crate::lights::Lights;
        let sent: Sent = Rc::default();
        let mut daw = Daw::new();
        let mpk = "MPK mini 3:MPK mini 3 MIDI 1 20:0".to_string();
        daw.sync(&[KEYS.to_string(), DAW.to_string(), mpk], |n| Some(Fake(n.to_string(), sent.clone())));
        let take = || -> Vec<Vec<u8>> {
            let all = sent.borrow_mut().drain(..).collect::<Vec<_>>();
            assert!(all.iter().all(|(n, _)| n == DAW), "{all:?}");
            all.into_iter().map(|m| m.1).collect()
        };
        take();
        let (mut l, t) = (Lights::default(), Instant::now());

        // First: every pad dim in the accent (lavender: 50), ▶ off
        daw.paint(&l.surface(t));
        let mut first: Vec<Vec<u8>> = (36..52).map(|k| vec![0x99, k, 50]).collect();
        first.push(vec![0xb0, 104, 0]);
        assert_eq!(take(), first);
        daw.paint(&l.surface(t));
        assert!(take().is_empty(), "nothing changed, nothing sent");

        // The kick's pad hit, then let go
        l.press(36, true);
        daw.paint(&l.surface(t));
        assert_eq!(take(), [vec![0x99, 36, 48]]);
        l.press(36, false);
        daw.paint(&l.surface(t));
        assert_eq!(take(), [vec![0x99, 36, 50]]);

        // Play, record, stop
        l.playing = true;
        daw.paint(&l.surface(t));
        assert_eq!(take(), [vec![0xb0, 104, 21]]);
        l.recording = true;
        daw.paint(&l.surface(t));
        assert_eq!(take(), [vec![0xb2, 104, 5]]);
        (l.playing, l.recording) = (false, false);
        daw.paint(&l.surface(t));
        assert_eq!(take(), [vec![0xb0, 104, 0]]);

        // DAW mode's start reports Session after Studio picked Drum: Drum again, and all painted anew there
        daw.set_layout(DAW, layout_report(&[0xbf, 3, 2]).unwrap(), Instant::now());
        assert_eq!(take(), [PADS_DRUM.to_vec()]);
        daw.paint(&l.surface(t));
        assert_eq!(take().len(), 17);
        assert!(sent.borrow().is_empty());

        // The user picks the Session layout: all again, on its notes; the kick is its lower left pad (112)
        let later = Instant::now() + SETTLE;
        daw.set_layout(DAW, layout_report(&[0xbf, 3, 2]).unwrap(), later);
        l.press(36, true);
        daw.paint(&l.surface(t));
        let session = take();
        assert_eq!(session.len(), 17);
        assert!(session.contains(&vec![0x90, 112, 48]) && session.contains(&vec![0x90, 103, 50]), "{session:?}");
        // Chords: the device's own lights, nothing sent
        daw.set_layout(DAW, layout_report(&[0xbf, 3, 3]).unwrap(), later);
        l.press(36, false);
        daw.paint(&l.surface(t));
        assert!(take().is_empty());
        assert_eq!(layout_report(&[0xbf, 9, 2]), None, "a pot mode report");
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
