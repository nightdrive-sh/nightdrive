// Every knob turned to its ends while notes play, alone, all at once and swept fast as a MIDI knob sends them (#5295:
// turning a sampled track's knobs on a Launchkey cut the sound). What comes out must stay a number and stay heard: a
// note's loudest 10 ms no more than LOST below the same note with the knobs at their defaults. The SoundFont cases need
// one (Fedora's fluid-soundfont-gm): without one they say so and pass; the synth's and the engine's run anywhere.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::fm::Fm;
use crate::fx::Delay;
use crate::instrument::Instrument;
use crate::project::{DelayParams, FmParams, Kind, Note, Project, ReverbParams, SoundParams, SynthParams, Track};
use crate::sampled::{Sampled, SoundBank};
use crate::synth::Synth;
use std::sync::Arc;

const SR: f32 = 48000.0;
/// Low to high: a fixed low-pass took the high ones furthest down
const KEYS: [u8; 4] = [48, 60, 72, 84];
/// Each key held this long, then let go
const HELD: usize = (SR as usize) * 7 / 10 / 32;
const GAP: usize = (SR as usize) / 10 / 32;
/// How far a turned knob may take a note down before it counts as cut (dB). Attack at its end, a 3 s swell, keeps a
/// 0.7 s note about 13 dB down: that is the knob doing what it says, not the sound gone
const LOST: f32 = 20.0;

/// A MIDI knob's value: one of its 128 steps
fn midi(v: f32) -> f32 {
    (v * 127.0).round() / 127.0
}

/// Up and down between the ends, a new value each block of 32: faster than any hand
fn sweep(block: usize) -> f32 {
    let x = (block % 64) as f32 / 32.0;
    midi(if x > 1.0 { 2.0 - x } else { x })
}

/// The loudest 10 ms of each key's note (dB), with `turn` setting the knobs before every block. Fails on a sample that
/// isn't a number.
fn loudest(inst: &mut dyn Instrument, turn: &mut dyn FnMut(&mut dyn Instrument, usize), what: &str) -> Vec<f32> {
    let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
    let mut block = 0;
    let mut out = Vec::new();
    for key in KEYS {
        let (mut window, mut n, mut best) = (0f32, 0, 0f32);
        for b in 0..HELD + GAP {
            if b == 0 {
                inst.note_on(key, 100);
            }
            if b == HELD {
                inst.note_off(key);
            }
            turn(inst, block);
            block += 1;
            inst.render(&mut l, &mut r);
            for (a, c) in l.iter().zip(r.iter()) {
                assert!(a.is_finite() && c.is_finite(), "{what}: a sample that isn't a number, key {key}");
                window += a * a + c * c;
            }
            n += 1;
            if n == 15 {
                best = best.max(window / (2.0 * 480.0));
                (window, n) = (0.0, 0);
            }
        }
        out.push(10.0 * best.max(1e-20).log10());
    }
    out
}

fn assert_heard(default: &[f32], turned: &[f32], what: &str) {
    for ((key, d), t) in KEYS.iter().zip(default).zip(turned) {
        assert!(t - d > -LOST, "{what}: key {key} at {t:.1} dB, {d:.1} dB with the knobs at their defaults");
    }
}

fn bank() -> Option<SoundBank> {
    let b = SoundBank::find();
    if b.is_none() {
        eprintln!("no SoundFont: the sampled knobs' sweep is skipped");
    }
    b
}

/// A sampled track's six knobs, by name
fn set_knob(p: &mut SoundParams, k: usize, v: f32) {
    match k {
        0 => p.bright = v,
        1 => p.resonance = v,
        2 => p.attack = v,
        3 => p.release = v,
        4 => p.drive = v,
        _ => p.tune = v,
    }
}
const SOUND_KNOBS: [&str; 6] = ["Brightness", "Resonance", "Attack", "Release", "Drive", "Tune"];

#[test]
fn every_knob_of_a_sampled_track_at_its_ends_and_swept_leaves_its_notes_heard() {
    let Some(bank) = bank() else { return };
    // Calliope Lead, as Jari heard it cut, and a piano, whose high notes are mostly overtones
    for program in [82u8, 0] {
        let play = |turn: &mut dyn FnMut(&mut SoundParams, usize), what: &str| {
            let mut s = Sampled::new(&bank, SR, program, false);
            let mut p = SoundParams::default();
            loudest(
                &mut s,
                &mut |inst, b| {
                    turn(&mut p, b);
                    inst.set_sound(&p);
                },
                &format!("program {program}, {what}"),
            )
        };
        let default = play(&mut |_, _| {}, "defaults");
        for (k, name) in SOUND_KNOBS.iter().enumerate() {
            // A piano dies away within a second: Attack's slow swell over it leaves it near silent, as it says. Attack
            // is the Calliope's to show
            if program == 0 && k == 2 {
                continue;
            }
            for end in [0.0, 1.0] {
                let what = format!("{name} at {end}");
                assert_heard(&default, &play(&mut |p, _| set_knob(p, k, end), &what), &what);
            }
            let what = format!("{name} swept");
            assert_heard(&default, &play(&mut |p, b| set_knob(p, k, sweep(b)), &what), &what);
        }
        // The filter at its darkest and ringing most, driven hardest: the case the task named
        let worst = |p: &mut SoundParams, _: usize| {
            (p.bright, p.resonance, p.drive) = (0.0, 1.0, 1.0);
        };
        assert_heard(&default, &play(&mut { worst }, "dark, ringing, driven"), "dark, ringing, driven");
        // All six swept at once, each a step out of the others' phase
        let all = |p: &mut SoundParams, b: usize| {
            for k in 0..6 {
                set_knob(p, k, sweep(b + k * 11));
            }
            // Attack swept with the rest would hold some notes in a swell: kept short, as Attack's own run covers it
            p.attack = midi(p.attack * 0.2);
        };
        assert_heard(&default, &play(&mut { all }, "all swept"), "all swept");
    }
}

/// The synth's knobs, as the panel and a MIDI keyboard turn them
fn set_synth(p: &mut SynthParams, k: usize, v: f32) {
    match k {
        0 => p.wave = v,
        1 => p.bright = v,
        2 => p.shape = v,
        3 => p.length = v,
        4 => p.width = v,
        5 => p.motion = v,
        6 => p.bite = v,
        7 => p.sub = v,
        8 => p.resonance = v,
        _ => p.glide = v,
    }
}
const SYNTH_KNOBS: [&str; 10] =
    ["Wave", "Bright", "Shape", "Length", "Width", "Motion", "Bite", "Sub", "Resonance", "Glide"];

#[test]
fn every_knob_of_the_synth_at_its_ends_and_swept_stays_a_number_and_heard() {
    let play = |turn: &mut dyn FnMut(&mut SynthParams, usize), what: &str| {
        let mut p = SynthParams::default();
        let mut s = Synth::new(&p, SR);
        loudest(
            &mut s,
            &mut |inst, b| {
                turn(&mut p, b);
                inst.set_synth(&p);
            },
            what,
        )
    };
    let default = play(&mut |_, _| {}, "defaults");
    for (k, name) in SYNTH_KNOBS.iter().enumerate() {
        for end in [0.0, 1.0] {
            let what = format!("synth {name} at {end}");
            assert_heard(&default, &play(&mut |p, _| set_synth(p, k, end), &what), &what);
        }
        let what = format!("synth {name} swept");
        assert_heard(&default, &play(&mut |p, b| set_synth(p, k, sweep(b)), &what), &what);
    }
    let all = |p: &mut SynthParams, b: usize| {
        for k in 0..10 {
            set_synth(p, k, sweep(b + k * 7));
        }
        p.octave = (b / 200 % 7) as i32 - 3;
        // Mono switched lets go of what sounds (synth.rs), on purpose: never as a note starts, or that note would be
        // let go at once and count as lost
        p.mono = (b + 150) / 300 % 2 == 1;
    };
    assert_heard(&default, &play(&mut { all }, "synth all swept"), "synth all swept");
}

/// The FM synth's knobs (fm_map.rs), the same way
fn set_fm(p: &mut FmParams, k: usize, v: f32) {
    match k {
        0 => p.tone = v,
        1 => p.shape = v,
        2 => p.bell = v,
        3 => p.length = v,
        4 => p.bite = v,
        5 => p.width = v,
        6 => p.motion = v,
        _ => p.glide = v,
    }
}
const FM_KNOBS: [&str; 8] = ["Tone", "Shape", "Bell", "Length", "Bite", "Width", "Motion", "Glide"];

#[test]
fn every_knob_of_the_fm_synth_at_its_ends_and_swept_stays_a_number_and_heard() {
    let play = |turn: &mut dyn FnMut(&mut FmParams, usize), what: &str| {
        let mut p = FmParams::default();
        let mut s = Fm::new(&p, SR);
        loudest(
            &mut s,
            &mut |inst, b| {
                turn(&mut p, b);
                inst.set_fm(&p);
            },
            what,
        )
    };
    let default = play(&mut |_, _| {}, "defaults");
    for (k, name) in FM_KNOBS.iter().enumerate() {
        for end in [0.0, 1.0] {
            let what = format!("FM {name} at {end}");
            assert_heard(&default, &play(&mut |p, _| set_fm(p, k, end), &what), &what);
        }
        let what = format!("FM {name} swept");
        assert_heard(&default, &play(&mut |p, b| set_fm(p, k, sweep(b)), &what), &what);
    }
    let all = |p: &mut FmParams, b: usize| {
        for k in 0..8 {
            set_fm(p, k, sweep(b + k * 7));
        }
        p.octave = (b / 200 % 7) as i32 - 3;
        p.mono = (b + 150) / 300 % 2 == 1;
    };
    assert_heard(&default, &play(&mut { all }, "FM all swept"), "FM all swept");
}

/// An instrument gone wrong: a sample that isn't a number once a note starts, until it is stopped hard
struct Broken {
    bad: bool,
}
impl Instrument for Broken {
    fn note_on(&mut self, _key: u8, _vel: u8) {
        self.bad = true;
    }
    fn note_off(&mut self, _key: u8) {}
    fn all_off(&mut self, hard: bool) {
        if hard {
            self.bad = false;
        }
    }
    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        let v = if self.bad { f32::NAN } else { 0.0 };
        l.fill(v);
        r[0] = f32::INFINITY;
        r[1..].fill(v);
    }
}

fn track(id: u32, kind: Kind, notes: Vec<Note>) -> Track {
    Track { id, kind, reverb: 0.5, delay: 0.5, notes, ..Track::default() }
}

#[test]
fn a_track_that_goes_wrong_is_reset_and_the_rest_play_on() {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SR, None);
    // A synth holding a long note across the song, and a broken track beside it, both sending to the reverb and delay
    let song = Project {
        bars: 1,
        tracks: vec![
            track(1, Kind::Synth, vec![Note { t: 0.0, len: 4.0, key: 60, vel: 100, fx: 0 }]),
            track(2, Kind::Synth, Vec::new()),
        ],
        ..Project::default()
    };
    control.set_project(&song);
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    engine.render(&mut l, &mut r);
    control.send(Cmd::Track(Box::new(crate::control::mix_of(&song.tracks[1])), Some(Box::new(Broken { bad: false }))));
    control.send(Cmd::Play(0.0));
    control.send(Cmd::NoteOn { track: 2, key: 60, vel: 100, secs: None });
    let mut late = 0f32;
    for b in 0..200 {
        engine.render(&mut l, &mut r);
        assert!(l.iter().chain(r.iter()).all(|v| v.is_finite()), "block {b}: the mix isn't a number");
        if b >= 150 {
            late = late.max(l.iter().fold(0f32, |m, v| m.max(v.abs())));
        }
        if b == 100 {
            // Played again later: it goes wrong again and is reset again
            control.send(Cmd::NoteOn { track: 2, key: 62, vel: 100, secs: None });
        }
    }
    assert!(late > 0.01, "the synth beside it is still heard: {late}");
}

#[test]
fn the_songs_reverb_and_delay_at_their_ends_stay_numbers_and_die_away() {
    for (size, tone, time, feedback) in [(1.0, 0.0, 0.0, 1.0), (1.0, 1.0, 4.0, 1.0), (0.0, 0.0, 0.0625, 0.0)] {
        let (ce, ee) = engine::link();
        let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
        let mut control = Control::new(ce, SR, None);
        let song = Project {
            bars: 1,
            reverb: ReverbParams { size, tone },
            delay: DelayParams { time, feedback, tone },
            tracks: vec![track(1, Kind::Synth, vec![Note { t: 0.0, len: 1.0, key: 60, vel: 127, fx: 0 }])],
            ..Project::default()
        };
        control.set_project(&song);
        control.send(Cmd::Play(0.0));
        let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
        let mut heard = 0f32;
        for b in 0..(SR as usize * 2 / 256) {
            engine.render(&mut l, &mut r);
            assert!(l.iter().chain(r.iter()).all(|v| v.is_finite()), "{size} {tone} {time} {feedback}: block {b}");
            heard = heard.max(l.iter().fold(0f32, |m, v| m.max(v.abs())));
        }
        assert!(heard > 0.01);
        // Stopped twice (silence now), nothing rings on
        control.send(Cmd::Stop);
        control.send(Cmd::Stop);
        engine.render(&mut l, &mut r);
        engine.render(&mut l, &mut r);
        assert!(l.iter().all(|v| v.abs() < 1e-6), "{size} {tone} {time} {feedback}: still ringing after a stop");
    }
}

#[test]
fn a_delay_gone_wrong_plays_echoes_again_once_cleared() {
    let mut d = Delay::new(SR);
    d.set(&DelayParams { time: 0.25, feedback: 0.6, tone: 0.5 }, 120.0);
    // 0.25 beat at 120 is 6000 samples: a NaN let in goes round through the repeats' filters
    let (mut l, mut r) = (vec![f32::NAN; 32], vec![0f32; 32]);
    d.process(&mut l, &mut r);
    for _ in 0..400 {
        l.fill(0.0);
        r.fill(0.0);
        d.process(&mut l, &mut r);
    }
    d.clear();
    // An impulse: its echo comes back, a number
    let mut heard = 0f32;
    for b in 0..800 {
        l.fill(0.0);
        r.fill(0.0);
        if b == 0 {
            (l[0], r[0]) = (1.0, 1.0);
        }
        d.process(&mut l, &mut r);
        assert!(l.iter().chain(r.iter()).all(|v| v.is_finite()), "block {b} after clear() isn't a number");
        heard = heard.max(l.iter().chain(r.iter()).fold(0f32, |m, v| m.max(v.abs())));
    }
    assert!(heard > 0.1, "an echo: {heard}");
}
