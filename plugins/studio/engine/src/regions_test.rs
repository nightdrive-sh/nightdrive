// Linked copies of notes (#5323) are the window's alone (app/regions.js): a song's `notes` are every note heard, the
// linked copies' included, and its `patterns` and `regions` say which are linked. The engine plays `notes` as they are,
// so an export of such a song is the same, sample for sample, as one of the same notes with nothing linked; and a song
// saved through it keeps the patterns and regions as they came.
use crate::project::Project;
use crate::render;
use serde_json::{json, Value};

fn note(t: f64, key: u8) -> Value {
    json!({ "t": t, "len": 0.5, "key": key, "vel": 100 })
}

fn song(linked: bool) -> Value {
    // Two chords as a pattern, heard at beat 0 (its source) and at beat 4 (a copy), and a note of the track's own
    let chord = [note(0.0, 57), note(0.0, 60), note(1.0, 64)];
    let mut notes = vec![];
    for start in [0.0, 4.0] {
        for n in &chord {
            let mut m = n.clone();
            m["t"] = json!(n["t"].as_f64().unwrap() + start);
            if linked {
                m["r"] = json!(if start == 0.0 { 1 } else { 2 });
            }
            notes.push(m);
        }
    }
    let mut own = note(2.0, 69);
    if linked {
        own["r"] = json!(0);
    }
    notes.push(own);
    let mut track = json!({ "id": 1, "name": "Keys", "kind": "synth", "volume": 0.8, "reverb": 0, "delay": 0,
                            "notes": notes });
    if linked {
        track["patterns"] = json!([{ "id": 1, "len": 2, "notes": chord }]);
        track["regions"] = json!([{ "id": 1, "pattern": 1, "start": 0 }, { "id": 2, "pattern": 1, "start": 4 }]);
    }
    json!({ "version": 1, "name": "Linked", "tempo": 120, "bars": 2, "beatsPerBar": 4, "tracks": [track] })
}

#[test]
fn an_export_of_linked_copies_is_their_notes() {
    let linked: Project = serde_json::from_value(song(true)).unwrap();
    let plain: Project = serde_json::from_value(song(false)).unwrap();
    let a = render::render(&linked, None);
    let b = render::render(&plain, None);
    assert!(a.iter().any(|v| *v != 0.0), "the notes are heard");
    assert_eq!(a, b);
}

#[test]
fn a_save_keeps_the_patterns_and_regions() {
    let p: Project = serde_json::from_value(song(true)).unwrap();
    let back = serde_json::to_value(&p).unwrap();
    let t = &back["tracks"][0];
    assert_eq!(t["patterns"], song(true)["tracks"][0]["patterns"]);
    assert_eq!(t["regions"], song(true)["tracks"][0]["regions"]);
    assert_eq!(t["notes"].as_array().unwrap().len(), 7);
}
