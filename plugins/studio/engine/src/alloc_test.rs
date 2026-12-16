// The audio thread neither allocates nor frees while it takes the window's edits (#5185): a counting allocator
// watches Engine::render as each kind of edit arrives, and Control::sweep, where what they replaced is dropped instead.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::{Kind, Note, Project, Track};
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::sync::Arc;

struct Counting;

thread_local! {
    // Counted only on the thread that turns it on, so other tests running beside it don't count
    static ON: Cell<bool> = const { Cell::new(false) };
    static ALLOCS: Cell<usize> = const { Cell::new(0) };
    static FREES: Cell<usize> = const { Cell::new(0) };
}

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        if ON.with(Cell::get) {
            ALLOCS.with(|c| c.set(c.get() + 1));
        }
        System.alloc(l)
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        if ON.with(Cell::get) {
            FREES.with(|c| c.set(c.get() + 1));
        }
        System.dealloc(p, l)
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        if ON.with(Cell::get) {
            ALLOCS.with(|c| c.set(c.get() + 1));
        }
        System.realloc(p, l, n)
    }
}

#[global_allocator]
static A: Counting = Counting;

/// Allocations and frees while f runs
fn count(f: impl FnOnce()) -> (usize, usize) {
    ALLOCS.with(|c| c.set(0));
    FREES.with(|c| c.set(0));
    ON.with(|c| c.set(true));
    f();
    ON.with(|c| c.set(false));
    (ALLOCS.with(Cell::get), FREES.with(Cell::get))
}

fn track(id: u32, kind: Kind, kit: &str, keys: &[u8]) -> Track {
    let notes = keys.iter().enumerate().map(|(i, &key)| Note { t: i as f64 * 0.5, len: 0.4, key, vel: 100 }).collect();
    Track { id, kind, kit: kit.into(), notes, ..Track::default() }
}

fn song(tracks: Vec<Track>) -> Project {
    Project { tracks, ..Project::default() }
}

type Edit<'a> = Box<dyn Fn(&mut Control) + 'a>;

#[test]
fn edits_reach_the_audio_thread_without_allocating_there() {
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(sr, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, sr, None);
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    fn play(engine: &mut Engine, l: &mut [f32], r: &mut [f32]) {
        for _ in 0..8 {
            engine.render(l, r);
        }
    }

    let a = track(1, Kind::Synth, "808", &[60, 64, 67, 72]);
    let b = track(2, Kind::Drums, "808", &[36, 38, 42]);
    let c = track(3, Kind::Synth, "808", &[48]);
    control.set_project(&song(vec![a.clone(), b.clone(), c]));
    control.send(Cmd::Play(0.0));
    // Warmed up: the first notes may size what the instruments keep
    play(&mut engine, &mut l, &mut r);

    let mut a2 = a.clone();
    a2.notes.pop();
    let mut b2 = b.clone();
    b2.kit = "909".into();
    let mut a3 = a2.clone();
    a3.volume = 0.5;
    a3.notes.push(Note { t: 1.75, len: 0.2, key: 74, vel: 90 });
    let mut a4 = a3.clone();
    a4.kind = Kind::Drums;

    let edits: Vec<(&str, Edit)> = vec![
        ("notes edited", Box::new(|c: &mut Control| c.set_project(&song(vec![a2.clone(), b.clone()])))),
        (
            "a track removed, a kit changed",
            Box::new(|c: &mut Control| c.set_project(&song(vec![a2.clone(), b2.clone()]))),
        ),
        ("a slider dragged", Box::new(|c: &mut Control| c.set_track(&a3))),
        ("an instrument replaced", Box::new(|c: &mut Control| c.set_track(&a4))),
    ];
    let mut swept = 0;
    for (what, edit) in edits {
        edit(&mut control);
        let (allocs, frees) = count(|| engine.render(&mut l, &mut r));
        assert_eq!((allocs, frees), (0, 0), "{what}: allocations and frees on the audio thread");
        swept += count(|| control.sweep()).1;
        play(&mut engine, &mut l, &mut r);
    }
    assert!(swept > 0, "what the edits replaced was dropped on the control side");
}

#[test]
fn a_chord_of_many_keys_plays_without_allocating() {
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(sr, ee, Arc::new(Shared::default()));
    let control = &mut Control::new(ce, sr, None);
    let mut mono = track(1, Kind::Synth, "808", &[]);
    mono.synth.mono = true;
    control.set_project(&song(vec![mono]));
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    engine.render(&mut l, &mut r);
    // More keys than a short list would hold, each previewed with a duration (timed) on a mono synth (held)
    for key in 40..80 {
        control.send(Cmd::NoteOn { track: 1, key, vel: 100, secs: Some(1.0) });
    }
    let (allocs, frees) = count(|| engine.render(&mut l, &mut r));
    assert_eq!((allocs, frees), (0, 0), "allocations and frees on the audio thread");
}

#[test]
fn a_sampled_tracks_knobs_turn_and_play_without_allocating() {
    // Needs a SoundFont (Fedora's fluid-soundfont-gm); without one there is no sampled instrument to watch
    let Some(bank) = crate::sampled::SoundBank::find() else { return };
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(sr, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, sr, Some(Arc::new(bank)));
    let mut t = track(1, Kind::Sampled, "808", &[60, 64, 67, 72, 76]);
    t.program = 89;
    t.sound.attack = 0.3;
    t.sound.release = 0.4;
    control.set_project(&song(vec![t.clone()]));
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    for _ in 0..8 {
        engine.render(&mut l, &mut r);
    }
    // Each knob turned in turn while notes swell in and fade out
    for (i, k) in ["bright", "resonance", "attack", "release", "drive", "tune"].iter().enumerate() {
        let v = 0.2 + 0.1 * i as f32;
        match *k {
            "bright" => t.sound.bright = v,
            "resonance" => t.sound.resonance = v,
            "attack" => t.sound.attack = v,
            "release" => t.sound.release = v,
            "drive" => t.sound.drive = v,
            _ => t.sound.tune = v,
        }
        control.set_track(&t);
        let (allocs, frees) = count(|| {
            for _ in 0..40 {
                engine.render(&mut l, &mut r)
            }
        });
        assert_eq!((allocs, frees), (0, 0), "{k} turned: allocations and frees on the audio thread");
        control.sweep();
    }
}

#[test]
fn fm_voices_play_and_turn_without_allocating() {
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(sr, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, sr, None);
    // More notes than its sixteen voices, so some are taken from others, and a mono FM bass gliding
    let mut t = track(1, Kind::Fm, "808", &[48, 52, 55, 60, 64, 67, 72, 76, 79, 84, 88, 91, 60, 64, 67, 72, 76, 79]);
    for n in t.notes.iter_mut() {
        n.t *= 0.1;
        n.len = 4.0;
    }
    let mut bass = track(2, Kind::Fm, "808", &[36, 38, 41, 43]);
    bass.fm.mono = true;
    bass.fm.glide = 0.3;
    control.set_project(&song(vec![t.clone(), bass]));
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    for _ in 0..8 {
        engine.render(&mut l, &mut r);
    }
    for (i, k) in ["tone", "shape", "bell", "length", "bite", "width", "motion", "mono"].iter().enumerate() {
        let v = 0.2 + 0.1 * i as f32;
        match *k {
            "tone" => t.fm.tone = v,
            "shape" => t.fm.shape = v,
            "bell" => t.fm.bell = v,
            "length" => t.fm.length = v,
            "bite" => t.fm.bite = v,
            "width" => t.fm.width = v,
            "motion" => t.fm.motion = v,
            _ => t.fm.mono = true,
        }
        control.set_track(&t);
        let (allocs, frees) = count(|| {
            for _ in 0..40 {
                engine.render(&mut l, &mut r)
            }
        });
        assert_eq!((allocs, frees), (0, 0), "{k} turned: allocations and frees on the audio thread");
        assert!(l.iter().any(|v| v.abs() > 1e-4), "{k}: the FM voices are playing");
        control.sweep();
    }
}

#[test]
fn effects_added_turned_and_taken_away_without_allocating_there() {
    // A track's effects (#5299): a new chain is built on the control side; a knob turned or an effect switched off
    // only sets the one the audio thread has
    use crate::project::Effect;
    use std::collections::BTreeMap;
    let fx = |kind: &str, on: bool, mix: f64| Effect {
        kind: kind.into(),
        on,
        params: [("mix".to_string(), serde_json::json!(mix))].into_iter().collect(),
        extra: BTreeMap::new(),
    };
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(sr, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, sr, None);
    let mut t = track(1, Kind::Synth, "808", &[60, 64, 67, 72]);
    control.set_project(&song(vec![t.clone()]));
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    for _ in 0..8 {
        engine.render(&mut l, &mut r);
    }
    let steps: Vec<(&str, Vec<Effect>)> = vec![
        ("effects added", vec![fx("drive", true, 1.0), fx("delay", true, 0.3), fx("reverb", true, 0.3)]),
        ("a knob turned", vec![fx("drive", true, 0.5), fx("delay", true, 0.6), fx("reverb", true, 0.3)]),
        ("one switched off", vec![fx("drive", false, 0.5), fx("delay", true, 0.6), fx("reverb", true, 0.3)]),
        ("one taken away", vec![fx("delay", true, 0.6), fx("reverb", true, 0.3)]),
        ("all taken away", vec![]),
    ];
    for (what, effects) in steps {
        t.effects = effects;
        control.set_track(&t);
        let (allocs, frees) = count(|| {
            for _ in 0..20 {
                engine.render(&mut l, &mut r)
            }
        });
        assert_eq!((allocs, frees), (0, 0), "{what}: allocations and frees on the audio thread");
        control.sweep();
    }
}
