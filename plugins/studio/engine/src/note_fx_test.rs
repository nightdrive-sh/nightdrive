// Effects on some of a track's notes (#5367), measured: a note in a group sounds through the group's chain and the
// rest of the song is the same to the sample; a group's reverb rings on past its note; a note naming a group the track
// doesn't have plays as one without; a song saves its groups as it read them; and a knob turned on a group, or the
// track sent without its notes (#5324), keeps the group playing rather than building it again. A note played from
// outside with its effect (#5373) sounds through the group as in the song. `cargo test
// note_fx_numbers -- --nocapture` prints the numbers.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::{Effect, Kind, Note, NoteFx, Project, Track};
use crate::render::SAMPLE_RATE;
use serde_json::json;
use std::collections::BTreeMap;
use std::sync::Arc;

const TEMPO: f64 = 120.0;
/// Samples (both channels) a beat lasts at TEMPO
const BEAT: usize = SAMPLE_RATE as usize; // 0.5 s a beat, two channels

fn effect(kind: &str, params: &[(&str, f64)]) -> Effect {
    let params = params.iter().map(|(k, v)| (k.to_string(), json!(v))).collect();
    Effect { kind: kind.into(), on: true, params, extra: BTreeMap::new() }
}

/// A synth track of four notes a beat apart, the third (beat 4) in group `fx` when it isn't 0
fn song(fx: u32, groups: Vec<NoteFx>) -> Project {
    let notes = [0.0, 2.0, 4.0, 6.0]
        .iter()
        .map(|&t| Note { t, len: 1.0, key: 60, vel: 100, fx: if t == 4.0 { fx } else { 0 } })
        .collect();
    let t = Track { id: 1, kind: Kind::Synth, notes, note_fx: groups, ..Track::default() };
    Project { tempo: TEMPO, bars: 2, tracks: vec![t], ..Project::default() }
}

fn group(id: u32, effects: Vec<Effect>) -> NoteFx {
    NoteFx { id, effects, extra: BTreeMap::new() }
}

/// A dark, hard-driven sound: plainly not the synth as it was
fn crunch() -> Vec<Effect> {
    vec![effect("drive", &[("drive", 1.0), ("tone", 0.1), ("mix", 1.0)]), effect("filter", &[("cutoff", 0.15)])]
}

fn rms(s: &[f32]) -> f32 {
    (s.iter().map(|v| v * v).sum::<f32>() / s.len().max(1) as f32).sqrt()
}

fn diff(a: &[f32], b: &[f32]) -> f32 {
    let n = a.len().min(b.len());
    rms(&a[..n].iter().zip(&b[..n]).map(|(x, y)| x - y).collect::<Vec<_>>())
}

/// What differs between two renders: up to where, at most, they are the same sample for sample
fn same_until(a: &[f32], b: &[f32]) -> usize {
    a.iter().zip(b).position(|(x, y)| x != y).unwrap_or(a.len().min(b.len()))
}

#[test]
fn a_note_in_a_group_sounds_through_its_chain_and_the_rest_is_unchanged() {
    let plain = crate::render::render(&song(0, vec![]), None);
    let with = crate::render::render(&song(1, vec![group(1, crunch())]), None);
    // Everything before the third note, the same to the sample: the group's instrument is silent until it plays
    let first = same_until(&plain, &with);
    assert!(first >= 4 * BEAT, "differs from sample {first}, before the note's beat 4 ({})", 4 * BEAT);
    // The note itself, plainly different
    let note = 4 * BEAT..5 * BEAT;
    let d = diff(&plain[note.clone()], &with[note.clone()]);
    assert!(d > 0.2 * rms(&plain[note]), "the note through its group changed by {d} only");
    // The fourth note again as without the group (the drive's own tail is short): within a hair
    let last = 6 * BEAT + BEAT / 2..7 * BEAT;
    assert!(diff(&plain[last.clone()], &with[last.clone()]) < 1e-4 * rms(&plain[last]).max(1e-3));
}

#[test]
fn a_groups_reverb_rings_past_its_note() {
    let dry = crate::render::render(&song(1, vec![group(1, vec![])]), None);
    let wet = crate::render::render(
        &song(1, vec![group(1, vec![effect("reverb", &[("size", 0.9), ("decay", 0.9), ("mix", 0.7)])])]),
        None,
    );
    // Beat 5.5 to 6: the note let go at 5 and faded, the next not yet begun
    let gap = 5 * BEAT + BEAT / 2..6 * BEAT;
    assert!(
        rms(&wet[gap.clone()]) > 10.0 * rms(&dry[gap.clone()]).max(1e-5),
        "no tail: {} vs {}",
        rms(&wet[gap.clone()]),
        rms(&dry[gap])
    );
}

#[test]
fn a_note_naming_a_group_the_track_lacks_plays_as_one_without() {
    let plain = crate::render::render(&song(0, vec![]), None);
    let stray = crate::render::render(&song(9, vec![group(1, crunch())]), None);
    assert_eq!(same_until(&plain, &stray), plain.len().min(stray.len()));
}

#[test]
fn a_song_saves_its_groups_and_the_notes_fx_as_it_read_them() {
    let text = r#"{"tracks":[{"id":1,"notes":[{"t":0,"len":1,"key":60,"vel":100,"fx":2},{"t":1,"len":1,"key":62,"vel":100}],
        "noteFx":[{"id":2,"effects":[{"type":"chorus","on":true,"params":{"depth":0.5}}],"name":"kept"}]}]}"#;
    let p: Project = serde_json::from_str(text).unwrap();
    assert_eq!(p.tracks[0].notes[0].fx, 2);
    assert_eq!(p.tracks[0].note_fx[0].effects[0].kind, "chorus");
    let out = serde_json::to_value(&p).unwrap();
    let t = &out["tracks"][0];
    assert_eq!(t["notes"][0]["fx"], 2);
    assert!(t["notes"][1].get("fx").is_none(), "no fx, none written");
    assert_eq!(t["noteFx"][0]["name"], "kept", "a key of a newer Studio's kept");
    let bare: Project = serde_json::from_str(r#"{"tracks":[{"id":1}]}"#).unwrap();
    assert!(serde_json::to_value(&bare).unwrap()["tracks"][0].get("noteFx").is_none());
}

/// The engine and its control side, the song sent and played from the start, with a reader of what it plays
struct Live {
    engine: Engine,
    control: Control,
}

impl Live {
    fn new(p: &Project) -> Live {
        let (ce, ee) = engine::link();
        let sr = SAMPLE_RATE as f32;
        let mut live =
            Live { engine: Engine::new(sr, ee, Arc::new(Shared::default())), control: Control::new(ce, sr, None) };
        live.control.set_project(p);
        live.control.send(Cmd::Play(0.0));
        live
    }
    fn play(&mut self, beats: f64) -> Vec<f32> {
        let frames = (beats * 60.0 / TEMPO * SAMPLE_RATE as f64) as usize;
        let (mut l, mut r) = (vec![0f32; frames], vec![0f32; frames]);
        for (a, b) in l.chunks_mut(256).zip(r.chunks_mut(256)) {
            self.engine.render(a, b);
        }
        l.iter().zip(&r).flat_map(|(a, b)| [*a, *b]).collect()
    }
}

#[test]
fn a_knob_or_a_track_sent_without_notes_keeps_the_group_playing() {
    let p = song(1, vec![group(1, crunch())]);
    let mut a = Live::new(&p);
    let mut b = Live::new(&p);
    a.play(4.5);
    b.play(4.5);
    // Halfway through the grouped note: b's group gets a knob's step, its track sent without its notes
    let mut t = p.tracks[0].clone();
    t.note_fx[0].effects[1].params.insert("cutoff".into(), json!(0.16));
    t.notes.clear();
    b.control.set_track(&t, true);
    let (sa, sb) = (a.play(0.5), b.play(0.5));
    // The same note on: a knob a hair away changes it a hair, where a group built again would have cut it
    assert!(rms(&sb) > 0.5 * rms(&sa), "the note was cut: {} vs {}", rms(&sb), rms(&sa));
    assert!(diff(&sa, &sb) < 0.2 * rms(&sa), "differs by {} of {}", diff(&sa, &sb), rms(&sa));
    assert_eq!(b.engine.group_ids(1), vec![1]);
}

#[test]
fn the_pitch_wheel_bends_a_groups_notes_too() {
    // Only the grouped note (beat 4) sounds from 4.5 on: bent there, it differs from the one not bent
    let p = song(1, vec![group(1, vec![])]);
    let (mut a, mut b) = (Live::new(&p), Live::new(&p));
    a.play(4.5);
    b.play(4.5);
    b.control.send(Cmd::Bend { track: 1, semis: 2.0 });
    let (sa, sb) = (a.play(0.4), b.play(0.4));
    assert!(diff(&sa, &sb) > 0.2 * rms(&sa), "not bent: differs by {} of {}", diff(&sa, &sb), rms(&sa));
}

/// A note played from outside (a click, a note drawn, the velocity wheel's audition: noteOn with its duration) with
/// effect `fx` on the song's track, stopped, a beat long; what it sounds like for `beats`
fn live_note(fx: u32, beats: f64) -> Vec<f32> {
    let mut p = song(1, vec![group(1, crunch())]);
    p.tracks[0].notes.clear();
    let mut live = Live::new(&p);
    live.control.send(Cmd::Stop);
    live.control.send(Cmd::NoteOn { track: 1, key: 60, vel: 100, secs: Some(0.5), fx });
    live.play(beats)
}

#[test]
fn a_note_played_with_its_effect_sounds_through_the_groups_chain() {
    // #5373: on the group's instrument, through its chain, as the song plays it at beat 4
    let plain = live_note(0, 1.0);
    let with = live_note(1, 1.0);
    let d = diff(&plain, &with);
    assert!(d > 0.2 * rms(&plain), "the note through its group changed by {d} only");
    let song = crate::render::render(&song(1, vec![group(1, crunch())]), None);
    let played = &song[4 * BEAT..5 * BEAT];
    assert!(diff(played, &with) < 0.05 * rms(played), "differs from the song's by {} of {}", diff(played, &with), rms(played));
    // Its duration lets it go on the group's instrument: silent by the end of the next beat
    let tail = live_note(1, 3.0);
    let end = &tail[tail.len() - BEAT / 2..];
    assert!(rms(end) < 1e-3 * rms(&with), "still sounding: {}", rms(end));
    // A group the track lacks, or none: the track's own instrument, the same to the sample
    assert_eq!(same_until(&plain, &live_note(9, 1.0)), plain.len());
}

#[test]
fn note_fx_numbers() {
    let plain = crate::render::render(&song(0, vec![]), None);
    let with = crate::render::render(&song(1, vec![group(1, crunch())]), None);
    let note = 4 * BEAT..5 * BEAT;
    println!(
        "same until sample {} (the note at {}); the note's rms {:.4} plain, {:.4} through the group, difference {:.4}",
        same_until(&plain, &with),
        4 * BEAT,
        rms(&plain[note.clone()]),
        rms(&with[note.clone()]),
        diff(&plain[note.clone()], &with[note])
    );
}
