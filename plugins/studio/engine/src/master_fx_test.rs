// The master's effects (#5382), in place of the shared reverb and delay every track sent to: the whole mix goes through
// them before the limiter, a new shape builds a new chain and a knob's turn only sets it, an export rings on for their
// tails, and an old song's sends and shared reverb are read as nothing at all.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::fx_kinds::FxKind;
use crate::project::{Effect, Kind, Note, Project, Track};
use crate::render::render;
use serde_json::json;
use std::sync::Arc;

const SR: usize = 48000;

fn effect(kind: &str, knobs: &[(&str, f64)]) -> Effect {
    Effect {
        kind: kind.into(),
        on: true,
        params: knobs.iter().map(|(k, v)| (k.to_string(), json!(v))).collect(),
        extra: Default::default(),
    }
}

fn hall() -> Effect {
    effect("reverb", &[("size", 0.9), ("decay", 0.9), ("tone", 0.5), ("mix", 0.6)])
}

/// One short note on a synth, then nothing: what follows it is the effects' tail
fn song(effects: Vec<Effect>) -> Project {
    let notes = vec![Note { t: 0.0, len: 0.25, key: 60, vel: 110, fx: 0 }];
    Project {
        tempo: 120.0,
        bars: 1,
        tracks: vec![Track { id: 1, kind: Kind::Synth, notes, ..Track::default() }],
        effects,
        ..Project::default()
    }
}

/// The left side's energy from `from` to `to` seconds into an export
fn energy(out: &[f32], from: f64, to: f64) -> f64 {
    let (a, b) = ((from * SR as f64) as usize, (to * SR as f64) as usize);
    out.chunks(2).skip(a).take(b - a).map(|s| (s[0] as f64).powi(2)).sum()
}

#[test]
fn a_master_reverb_rings_on_after_the_note() {
    let dry = render(&song(vec![]), None);
    let wet = render(&song(vec![hall()]), None);
    // The note and its release are over by 0.8 s: the room is still heard after it
    let (d, w) = (energy(&dry, 0.8, 1.6), energy(&wet, 0.8, 1.6));
    assert!(w > d * 100.0 + 1e-6, "the tail: {d} dry, {w} through the master's reverb");
    assert!(wet.iter().all(|v| v.is_finite() && v.abs() <= 1.0));
}

#[test]
fn an_export_rings_on_for_the_masters_delay() {
    let plain = render(&song(vec![]), None).len();
    let dub = effect("delay", &[("time", 1.0), ("feedback", 0.9), ("tone", 0.5), ("spread", 0.0), ("mix", 0.5)]);
    let echoed = render(&song(vec![dub]), None).len();
    assert!(echoed > plain + SR * 2 * 2, "{plain} → {echoed} samples");
}

#[test]
fn a_knob_turned_keeps_the_masters_chain_and_a_new_shape_replaces_it() {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR as f32, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SR as f32, None);
    let mut p = song(vec![effect("drive", &[("drive", 0.5)]), hall()]);
    control.set_project(&p);
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; 512], vec![0f32; 512]);
    for _ in 0..20 {
        engine.render(&mut l, &mut r);
    }
    assert_eq!(engine.master_kinds(), vec![FxKind::Drive, FxKind::Reverb]);
    // A knob's step: the same chain goes on, so the room's tail isn't cut
    p.effects[1].params.insert("mix".into(), json!(0.2));
    control.set_master(&p.effects);
    engine.render(&mut l, &mut r);
    assert!(l.iter().any(|v| *v != 0.0), "still ringing");
    assert_eq!(engine.master_kinds(), vec![FxKind::Drive, FxKind::Reverb]);
    // Drive taken away: a chain of the new shape, which keeps the reverb (and the old drive fading out in its room)
    p.effects.remove(0);
    control.set_master(&p.effects);
    for _ in 0..20 {
        engine.render(&mut l, &mut r);
    }
    assert_eq!(engine.master_kinds(), vec![FxKind::Reverb]);
    // All taken away: the mix as it is
    control.set_master(&[]);
    for _ in 0..20 {
        engine.render(&mut l, &mut r);
    }
    assert!(engine.master_kinds().is_empty());
}

#[test]
fn an_old_songs_sends_and_shared_reverb_are_nothing_now() {
    // A song saved before #5382: the shared reverb and delay, and each track's sends to them
    let old = json!({
        "tempo": 120, "bars": 1,
        "reverb": { "size": 0.9, "tone": 0.5 }, "delay": { "time": 0.75, "feedback": 0.8, "tone": 0.5 },
        "tracks": [ { "id": 1, "kind": "synth", "reverb": 0.8, "delay": 0.6,
                      "notes": [ { "t": 0, "len": 0.25, "key": 60, "vel": 110 } ] } ]
    });
    let p: Project = serde_json::from_value(old).unwrap();
    assert!(p.effects.is_empty());
    // Played dry, exactly as a song without them
    assert_eq!(render(&p, None), render(&song(vec![]), None));
    // A song with master effects keeps them on a save, and one without writes none
    let saved = serde_json::to_value(song(vec![hall()])).unwrap();
    assert_eq!(saved["effects"][0]["type"], "reverb");
    assert!(serde_json::to_value(song(vec![])).unwrap().get("effects").is_none());
}
