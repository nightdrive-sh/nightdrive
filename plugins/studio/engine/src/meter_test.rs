// Each track's meter (the window's mixer, #5322): a track that plays shows its level, a muted one none, a quieter one
// less, and a place left by a track taken away is emptied
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::{Kind, Note, Project, Track};
use std::sync::atomic::Ordering;
use std::sync::Arc;

fn track(id: u32, volume: f32, mute: bool) -> Track {
    let notes = (0..8).map(|i| Note { t: i as f64 * 0.5, len: 0.4, key: 60, vel: 110, fx: 0 }).collect();
    Track { id, kind: Kind::Synth, notes, volume, mute, ..Track::default() }
}

/// Plays a while, then reads and clears every meter as the control side does
fn meters(engine: &mut Engine, shared: &Shared) -> Vec<(u32, f32)> {
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    for _ in 0..40 {
        engine.render(&mut l, &mut r);
    }
    shared
        .meters
        .iter()
        .map(|m| (m.id.load(Ordering::Relaxed), f32::from_bits(m.peak.swap(0, Ordering::Relaxed))))
        .filter(|(id, _)| *id != 0)
        .collect()
}

#[test]
fn each_track_has_its_own_level() {
    let sr = 48000.0;
    let (ce, ee) = engine::link();
    let shared = Arc::new(Shared::default());
    let mut engine = Engine::new(sr, ee, shared.clone());
    let mut control = Control::new(ce, sr, None);
    control.set_project(&Project {
        tracks: vec![track(4, 1.0, false), track(7, 0.25, false), track(9, 1.0, true)],
        ..Project::default()
    });
    control.send(Cmd::Play(0.0));
    let m = meters(&mut engine, &shared);
    let ids: Vec<u32> = m.iter().map(|x| x.0).collect();
    assert_eq!(ids, vec![4, 7, 9], "the tracks' ids in the song's order");
    let (loud, quiet, muted) = (m[0].1, m[1].1, m[2].1);
    assert!(loud > 0.05, "a playing track shows: {loud}");
    assert!(quiet > 0.0 && quiet < loud * 0.5, "a quieter one less: {quiet} vs {loud}");
    assert_eq!(muted, 0.0, "a muted one nothing");

    control.set_project(&Project { tracks: vec![track(7, 0.25, false)], ..Project::default() });
    let m = meters(&mut engine, &shared);
    assert_eq!(m.iter().map(|x| x.0).collect::<Vec<_>>(), vec![7], "the places of tracks taken away are emptied");
}
