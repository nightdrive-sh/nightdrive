// serve.rs's tests, a file of their own to keep serve.rs small: what a MIDI message plays and becomes for the window
use super::*;

// What a note from each input plays, with track 2 picked and track 1 the first drum track (#5283)
fn plays(port: &str, ch: u8) -> Option<u32> {
    match midi::parse(&[0x90 | ch, 60, 100], midi::has_pads(port), None) {
        Some(MidiMsg::NoteOn { pad, .. }) => route(pad, Some(2), Some(1)),
        _ => None,
    }
}

#[test]
fn a_keyboard_plays_the_picked_track_on_any_channel() {
    let lpk = "LPK25 mk2:LPK25 mk2 MIDI 1 24:0";
    // Channel 1, a preset's channel (4) and General MIDI's drum channel 10: all the picked track
    for ch in [0, 3, 9] {
        assert_eq!(plays(lpk, ch), Some(2), "channel {}", ch + 1);
    }
}

#[test]
fn a_key_held_across_a_pick_lets_go_of_the_track_it_played() {
    let mut held = Held::new();
    held.insert((0, 0, 60), (Some(2), false));
    // Track 3 picked while the key is down: the note-off still goes to 2, and only once
    assert_eq!(key_up(&mut held, 0, 0, 60, Some(3)), Some(2));
    assert_eq!(key_up(&mut held, 0, 0, 60, Some(3)), Some(3));
}

// A Launchkey MK3 in DAW mode (#5288), as the device sends them: Play, a knob and a pad reach the window's play,
// the picked track's knob and the drum track
#[test]
fn a_launchkeys_play_knob_and_pad() {
    let mut lk = crate::launchkey::DawPort::default();
    let mut held = Held::new();
    let mut feed = |bytes: &[u8]| {
        let m = lk.parse(bytes).expect("a message Studio uses");
        on_midi(0, m, Some(2), Some(1), &mut held, 4.0)
    };
    let (cmd, ev) = feed(&[0xbf, 115, 127]);
    assert!(cmd.is_none());
    assert_eq!(ev, json!({"ev": "midi", "type": "button", "button": "play"}));
    let (_, ev) = feed(&[0xbf, 116, 127]);
    assert_eq!(ev["button"], "stop");
    let (_, ev) = feed(&[0xbf, 23, 100]);
    assert_eq!((ev["type"].as_str(), ev["knob"].as_u64(), ev["value"].as_u64()), (Some("cc"), Some(2), Some(100)));
    // A Session pad on the DAW port: the drum track, not the picked one
    let (cmd, ev) = feed(&[0x90, 112, 90]);
    assert!(matches!(cmd, Some(Cmd::NoteOn { track: 1, key: 36, vel: 90, .. })));
    assert_eq!(ev["track"], 1);
    let (cmd, _) = feed(&[0x90, 112, 0]);
    assert!(matches!(cmd, Some(Cmd::NoteOff { track: 1, key: 36 })));
    // The top row's fourth pad: GM's 43, a low tom, as the window gets it to record (drum_rec_test.py, #5379)
    let (_, ev) = feed(&[0x90, 99, 127]);
    assert_eq!(ev, json!({"ev": "midi", "type": "on", "ch": 9, "key": 43, "vel": 127, "track": 1, "beat": 4.0}));
    let (_, ev) = feed(&[0x90, 99, 0]);
    assert_eq!(ev, json!({"ev": "midi", "type": "off", "ch": 9, "key": 43, "track": 1, "beat": 4.0}));
    // A Drum-layout pad (the layout Studio picks), also on the DAW port
    let (cmd, _) = feed(&[0x99, 40, 112]);
    assert!(matches!(cmd, Some(Cmd::NoteOn { track: 1, key: 40, vel: 112, .. })));
    // A pad on the keys' port (standalone mode), as any pad device's
    let keys = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 MIDI In 24:0";
    assert_eq!(plays(keys, 9), Some(1));
    assert_eq!(plays(keys, 0), Some(2));
}

// A keyboard unplugged with keys down (#5317): their note-offs go to the tracks they played, though another is
// picked by then, and only that keyboard's; another's held key plays on
#[test]
fn an_unplugged_keyboards_held_keys_go_up() {
    let mut held = Held::new();
    let on = |key, pad| MidiMsg::NoteOn { ch: 0, key, vel: 100, pad };
    on_midi(1, on(60, false), Some(2), Some(5), &mut held, 0.0);
    on_midi(1, on(36, true), Some(2), Some(5), &mut held, 0.0);
    on_midi(1, on(64, false), Some(2), Some(5), &mut held, 0.0);
    on_midi(1, MidiMsg::NoteOff { ch: 0, key: 64, pad: false }, Some(2), Some(5), &mut held, 0.0);
    on_midi(7, on(67, false), Some(2), Some(5), &mut held, 0.0);
    let offs = unplugged(&held, 1);
    assert_eq!(offs.len(), 2, "the two keys still down on input 1");
    let sent: Vec<_> = offs
        .into_iter()
        .map(|m| match on_midi(1, m, Some(3), None, &mut held, 1.0) {
            (Some(Cmd::NoteOff { track, key }), ev) => (track, key, ev["type"].as_str().map(String::from)),
            _ => panic!("a note-off"),
        })
        .collect();
    assert_eq!(sent, vec![(5, 36, Some("off".into())), (2, 60, Some("off".into()))]);
    assert!(unplugged(&held, 1).is_empty());
    assert_eq!(unplugged(&held, 7).len(), 1, "the other keyboard's key is still down");
}

#[test]
fn an_mpk_minis_pads_play_the_drum_track() {
    let mpk = "MPK mini 3:MPK mini 3 MIDI 1 20:0";
    assert_eq!(plays(mpk, 9), Some(1));
    assert_eq!(plays(mpk, 0), Some(2));
    // No drum track: the pads play the picked one
    assert_eq!(route(true, Some(2), None), Some(2));
}
