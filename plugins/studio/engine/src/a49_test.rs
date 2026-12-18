// A Komplete Kontrol A49's reports as the device sent them (#5415's hid.log, 18.12.2026) read into Studio's messages,
// and what Studio writes to it: host mode, the lights, the display, and the keyboard given back.
use super::*;
use crate::a49_display::{frame, report};
use crate::a49_hid::hid_id;

/// An input report: these buttons down (bits), the knobs' counters and the 4-way knob's
fn input(bits: &[u32], knobs: [u16; 8], stick: u8) -> Vec<u8> {
    let mut r = vec![0u8; INPUT_LEN];
    r[0] = INPUT;
    let mask = bits.iter().fold(0u64, |a, b| a | 1 << b);
    r[1..6].copy_from_slice(&mask.to_le_bytes()[..5]);
    for (k, v) in knobs.iter().enumerate() {
        r[6 + 2 * k..8 + 2 * k].copy_from_slice(&v.to_le_bytes());
    }
    r[28] = stick | 0x50; // the high nibble, which nothing tried changed
    r[29] = 36; // the lowest key's note
    r
}

fn buttons(ms: Vec<MidiMsg>) -> Vec<Button> {
    ms.into_iter()
        .map(|m| match m {
            MidiMsg::Button(b) => b,
            m => panic!("{m:?}"),
        })
        .collect()
}

#[test]
fn each_button_as_pressed() {
    let mut r = Reader::default();
    let mut press = |bits: &[u32]| {
        let down = buttons(r.parse(&input(bits, [0; 8], 0)));
        assert!(r.parse(&input(&[], [0; 8], 0)).is_empty(), "let go: nothing");
        down
    };
    let cases: [(&[u32], &[Button]); 19] = [
        (&[9], &[Button::Play]),
        (&[11], &[Button::Stop]),
        // Rec alone punches in and out (#5428)
        (&[10], &[Button::Punch]),
        (&[6], &[Button::Restart]),
        (&[7], &[Button::Click]),
        (&[4], &[Button::Quantize]),
        (&[3], &[Button::Undo]),
        (&[14], &[Button::PrevTrack]),
        (&[15], &[Button::NextTrack]),
        (&[22], &[Button::PrevTrack]),
        (&[23], &[Button::NextTrack]),
        (&[21], &[Button::RowUp]),
        (&[24], &[Button::RowDown]),
        (&[12], &[Button::RowUp]),
        (&[13], &[Button::RowDown]),
        (&[33], &[Button::NextPage]),
        // Shift's own, and the buttons left to the keyboard or unused: nothing
        (&[0], &[]),
        (&[19], &[]),
        (&[18], &[]),
    ];
    for (bits, want) in cases {
        assert_eq!(press(bits), want, "{bits:?}");
    }
}

#[test]
fn shift_held_changes_what_they_do() {
    let mut r = Reader::default();
    assert!(r.parse(&input(&[0], [0; 8], 0)).is_empty(), "Shift down");
    for (bit, want) in [
        (9, Button::Restart),
        (3, Button::Redo),
        (4, Button::Humanize),
        (14, Button::PrevPage),
        (15, Button::NextPage),
        (22, Button::PrevEffect),
        (23, Button::NextEffect),
        (11, Button::Stop),
        // ⇧ Rec: from a stop, after the count-in (#5428)
        (10, Button::Record),
    ] {
        assert_eq!(buttons(r.parse(&input(&[0, bit], [0; 8], 0))), [want], "{bit}");
        r.parse(&input(&[0], [0; 8], 0));
    }
    r.parse(&input(&[], [0; 8], 0));
    assert_eq!(buttons(r.parse(&input(&[9], [0; 8], 0))), [Button::Play], "Shift let go");
}

#[test]
fn a_button_held_acts_once() {
    let mut r = Reader::default();
    assert_eq!(buttons(r.parse(&input(&[9], [0; 8], 0))), [Button::Play]);
    // Another report while Play is still down (a knob turned): Play isn't pressed again
    assert!(matches!(r.parse(&input(&[9], [8, 0, 0, 0, 0, 0, 0, 0], 0))[..], [MidiMsg::Turn { knob: 0, .. }]));
}

fn turns(ms: Vec<MidiMsg>) -> Vec<(u8, i32, bool)> {
    ms.into_iter()
        .map(|m| match m {
            MidiMsg::Turn { knob, delta, mix } => (knob, (delta * 1000.0).round() as i32, mix),
            m => panic!("{m:?}"),
        })
        .collect()
}

#[test]
fn the_knobs_turn_by_their_counters() {
    let mut r = Reader::default();
    let mut k = [0u16; 8];
    // The first report only says where the counters are, whatever they are and whatever else it says (#5416's review)
    k[0] = 40;
    assert_eq!(buttons(r.parse(&input(&[9], k, 0))), [Button::Play]);
    r.parse(&input(&[], k, 0));
    // Knob 1 a step clockwise, as the log's first (0 → 8 there)
    k[0] = 48;
    assert_eq!(turns(r.parse(&input(&[], k, 0))), [(0, 8, false)]);
    // Knob 8 back over the wrap: 0 → 992 is a step anticlockwise, and 992 → 8 two steps clockwise
    k[7] = 992;
    assert_eq!(turns(r.parse(&input(&[], k, 0))), [(7, -8, false)]);
    k[7] = 8;
    assert_eq!(turns(r.parse(&input(&[], k, 0))), [(7, 16, false)]);
    // Two at once, and with Shift held the mix's
    k[1] = 24;
    k[2] = 976;
    assert_eq!(turns(r.parse(&input(&[0], k, 0))), [(1, 24, true), (2, -24, true)]);
    // A jump too big for a turn (a counter not where it was thought) only says where the knob is
    k[3] = 500;
    assert!(r.parse(&input(&[], k, 0)).is_empty());
    k[3] = 508;
    assert_eq!(turns(r.parse(&input(&[], k, 0))), [(3, 8, false)]);
}

fn touches(ms: Vec<MidiMsg>) -> Vec<(u8, bool, bool)> {
    ms.into_iter()
        .map(|m| match m {
            MidiMsg::Touch { knob, on, mix } => (knob, on, mix),
            m => panic!("{m:?}"),
        })
        .collect()
}

#[test]
fn a_knob_touched_and_let_go() {
    let mut r = Reader::default();
    // Knob 1 touched (bit 25), then knob 8 (bit 32) as well, then knob 1 let go: each change once
    assert_eq!(touches(r.parse(&input(&[25], [0; 8], 0))), [(0, true, false)]);
    assert_eq!(touches(r.parse(&input(&[25, 32], [0; 8], 0))), [(7, true, false)]);
    assert!(r.parse(&input(&[25, 32], [0; 8], 0)).is_empty(), "still touched: nothing");
    assert_eq!(touches(r.parse(&input(&[32], [0; 8], 0))), [(0, false, false)]);
    // Shift pressed while knob 8 is touched says it again, as the mix's; let go, as the knob's own
    assert_eq!(touches(r.parse(&input(&[0, 32], [0; 8], 0))), [(7, true, true)]);
    assert_eq!(touches(r.parse(&input(&[32], [0; 8], 0))), [(7, true, false)]);
    assert_eq!(touches(r.parse(&input(&[], [0; 8], 0))), [(7, false, false)]);
    // Shift alone, nothing touched: nothing
    assert!(r.parse(&input(&[0], [0; 8], 0)).is_empty());
    // The keyboard gone while knobs 2 and 4 are touched: both let go, once (#5424's review)
    r.parse(&input(&[0, 26, 28], [0; 8], 0));
    assert_eq!(touches(r.let_go()), [(1, false, false), (3, false, false)]);
    assert!(r.let_go().is_empty());
}

#[test]
fn the_4_way_knob_turned_steps_the_effect_or_track() {
    let mut r = Reader::default();
    // The first report only says where its counter is
    assert!(r.parse(&input(&[], [0; 8], 7)).is_empty());
    assert_eq!(buttons(r.parse(&input(&[], [0; 8], 8))), [Button::NextEffect]);
    assert_eq!(buttons(r.parse(&input(&[], [0; 8], 6))), [Button::PrevEffect, Button::PrevEffect]);
    // Round the wrap: 15 → 1 two clicks clockwise
    r.parse(&input(&[], [0; 8], 15));
    assert_eq!(buttons(r.parse(&input(&[], [0; 8], 1))), [Button::NextEffect, Button::NextEffect]);
}

#[test]
fn other_reports_are_left_out() {
    let mut r = Reader::default();
    assert!(r.parse(&[0x02, 1, 2, 3]).is_empty());
    assert!(r.parse(&input(&[9], [0; 8], 0)[..20]).is_empty(), "short");
}

#[test]
fn the_lights() {
    let off = lights(&Panel::default());
    assert_eq!(off.len(), 22);
    assert_eq!(off[0], 0x80);
    // The buttons Studio uses dim, the others dark
    for bit in [0, 3, 4, 6, 7, 9, 10, 11, 12, 13, 14, 15] {
        assert_eq!(off[1 + bit], DIM, "{bit}");
    }
    for bit in [1, 2, 5, 8, 16, 17, 18, 19, 20] {
        assert_eq!(off[1 + bit], 0, "{bit}");
    }
    let on = lights(&Panel { playing: true, recording: true, metronome: true, lines: vec![] });
    assert_eq!((on[1 + 9], on[1 + 10], on[1 + 7]), (BRIGHT, BRIGHT, BRIGHT));
    assert_eq!(dark(), [0x80, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
}

#[test]
fn the_display_draws_its_lines() {
    let fb = frame(&["2 Bass".into(), "Effects: Delay".into()]);
    // "2": the font's columns from its first pixel; a space between letters
    assert_eq!(fb[0][..6], [0x72, 0x49, 0x49, 0x49, 0x46, 0]);
    // Lowercase as capitals: "a" is A's columns
    assert_eq!(fb[0][18..23], [0x7c, 0x12, 0x11, 0x12, 0x7c]);
    assert!(fb[2].iter().all(|&b| b == 0) && fb[3].iter().all(|&b| b == 0));
    // A line past 21 letters is cut; ä is drawn as A, an unknown letter as '?'
    let long = frame(&["x".repeat(30), "ä♪".into()]);
    assert_ne!(long[0][120..125], [0; 5]);
    assert_eq!(long[0][126..], [0, 0]);
    assert_eq!(long[1][..5], [0x7c, 0x12, 0x11, 0x12, 0x7c]);
    assert_eq!(long[1][6..11], [0x02, 0x01, 0x59, 0x09, 0x06]);
    // #5431's "›" between a track and its piece, and a minus, in letters the font has (> and -)
    let signs = frame(&["›−".into()]);
    assert_eq!(signs[0][..5], [0x00, 0x41, 0x22, 0x14, 0x08]);
    assert_eq!(signs[0][6..11], [0x08; 5]);
    // The reports: the header, then the two pages' 256 bytes with the bits turned (a set bit is dark)
    let top = report(&fb, 0);
    assert_eq!(top[..9], [0xe0, 0, 0, 0, 0, 0x80, 0, 2, 0]);
    assert_eq!(top.len(), 9 + 256);
    assert_eq!(top[9], !0x72);
    assert_eq!(top[9 + 128], !0x7f, "page 1's first column: E");
    let bottom = report(&fb, 1);
    assert_eq!(bottom[3], 2);
    assert!(bottom[9..].iter().all(|&b| b == 0xff), "blank: all lit off");
}

#[test]
fn a_knobs_bar_is_drawn_unbroken_from_block_letters() {
    // Full, half and empty cells: the filled part rows 1–6, the empty part their outline, no gap between letters
    let fb = frame(&["".into(), "".into(), "".into(), "██▌░".into()]);
    assert_eq!(fb[3][..12], [0x7e; 12]);
    assert_eq!(fb[3][12..18], [0x7e, 0x7e, 0x7e, 0x42, 0x42, 0x42]);
    assert_eq!(fb[3][18..24], [0x42; 6]);
    assert!(fb[3][24..].iter().all(|&b| b == 0));
    // An eighth lights one column, seven eighths five
    assert_eq!(
        frame(&["\u{258f}\u{2589}".into()])[0][..12],
        [0x7e, 0x42, 0x42, 0x42, 0x42, 0x42, 0x7e, 0x7e, 0x7e, 0x7e, 0x7e, 0x42]
    );
}

/// What a surface wrote, each write a report
#[derive(Default)]
struct Log(Vec<Vec<u8>>);
impl Write for Log {
    fn write(&mut self, b: &[u8]) -> io::Result<usize> {
        self.0.push(b.to_vec());
        Ok(b.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

#[test]
fn host_mode_painting_only_what_changed_and_given_back() {
    let mut s = Surface::start(Log::default()).unwrap();
    let mut p = Panel { lines: vec!["1 Drums".into(), "Sound".into()], ..Default::default() };
    s.paint(&p).unwrap();
    let first: Vec<u8> = s.out.0.iter().map(|r| r[0]).collect();
    assert_eq!(s.out.0[0], HOST_ON);
    assert_eq!(first, [0xa0, 0x80, 0xe0, 0xe0], "host mode, the lights, the display's halves");
    s.out.0.clear();
    s.paint(&p).unwrap();
    assert!(s.out.0.is_empty(), "nothing changed, nothing sent");
    // Playing: the lights only
    p.playing = true;
    s.paint(&p).unwrap();
    assert_eq!(s.out.0.len(), 1);
    assert_eq!(s.out.0[0][1 + 9], BRIGHT);
    s.out.0.clear();
    // Another track: the top half only
    p.lines[0] = "2 Bass".into();
    s.paint(&p).unwrap();
    assert_eq!(s.out.0.len(), 1);
    assert_eq!(s.out.0[0][3], 0);
    s.out.0.clear();
    // A knob turned (#5417): its name and bar on the bottom half only, as they change many times a second
    p.lines.extend(["3 Cutoff       1.2 KHZ".into(), "██████░░░░░░░░░░░░░░░".into()]);
    s.paint(&p).unwrap();
    assert_eq!(s.out.0.len(), 1);
    assert_eq!(s.out.0[0][3], 2);
    s.out.0.clear();
    s.release();
    assert_eq!(s.out.0, [dark().to_vec(), HOST_OFF.to_vec()]);
}

#[test]
fn an_engine_kept_from_the_devices_leaves_the_keyboard_alone() {
    use crate::a49_hid::wanted;
    assert!(wanted(None), "the user's Studio");
    // testwin's, the tests' and the bench's engines: an ALSA of their own, empty
    assert!(!wanted(Some(std::ffi::OsStr::new("/tmp/x/alsa.conf"))));
    assert!(!wanted(Some(std::ffi::OsStr::new(""))));
}

#[test]
fn a_hidraw_devices_ids() {
    let uevent =
        "DRIVER=hid-generic\nHID_ID=0003:000017CC:00001740\nHID_NAME=Native Instruments KOMPLETE KONTROL A49\n";
    assert_eq!(hid_id(uevent), Some((0x17cc, 0x1740)));
    assert_eq!(hid_id("DRIVER=x\n"), None);
    assert!(PRODUCTS.contains(&0x1740) && PRODUCTS.contains(&0x1730) && PRODUCTS.contains(&0x1750));
}
