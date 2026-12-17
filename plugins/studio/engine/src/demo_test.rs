// The demo song (#5352, demo.rs) as a new user meets it: framed in sections end to end, one to two minutes long, every
// note inside the song and in its key, every kind of instrument on it, and each section heard when it is rendered.
use crate::demo;
use crate::project::{Kind, Project};
use crate::render;

fn beats_to_secs(p: &Project, beats: f64) -> f64 {
    beats * 60.0 / p.tempo
}

#[test]
fn sections_frame_the_whole_song() {
    let p = demo::song();
    let sections = p.extra["sections"].as_array().expect("the demo has sections");
    let mut at = 0.0;
    for s in sections {
        assert_eq!(s["start"].as_f64().unwrap(), at, "{s}: sections follow each other with no gap");
        let len = s["len"].as_f64().unwrap();
        assert!(len > 0.0 && len % p.beats_per_bar as f64 == 0.0, "{s}: whole bars");
        at += len;
    }
    assert_eq!(at, p.song_beats(), "the sections end where the song does");
    let names: Vec<&str> = sections.iter().map(|s| s["name"].as_str().unwrap()).collect();
    for name in ["Intro", "Verse", "Chorus", "Outro"] {
        assert!(names.contains(&name), "a {name} among {names:?}");
    }
    // Saved as the window reads them: the song's own keys, beside its tracks
    let saved = serde_json::to_value(&p).unwrap();
    assert_eq!(saved["sections"].as_array().map(|l| l.len()), Some(sections.len()), "the sections saved with it");
    let secs = beats_to_secs(&p, p.song_beats());
    assert!((60.0..=120.0).contains(&secs), "{secs:.0} s: one to two minutes");
}

#[test]
fn notes_lie_inside_the_song_and_in_a_minor() {
    let p = demo::song();
    assert_eq!(p.extra["scale"]["root"], 9, "the roll's scale is A minor");
    // A natural minor's notes, and G♯ for the E major chord that leads back to A
    let key = [9, 11, 0, 2, 4, 5, 7, 8];
    for t in &p.tracks {
        assert!(!t.notes.is_empty(), "{} plays", t.name);
        for n in &t.notes {
            assert!(n.t >= 0.0 && n.t + n.len <= p.song_beats() + 1e-9, "{}: {n:?} inside the song", t.name);
            if t.kind != Kind::Drums {
                assert!(key.contains(&(n.key % 12)), "{}: {n:?} in A minor", t.name);
            }
        }
    }
}

#[test]
fn every_kind_of_instrument_plays() {
    let p = demo::song();
    let kits: Vec<&str> = p.tracks.iter().filter(|t| t.kind == Kind::Drums).map(|t| t.kit.as_str()).collect();
    assert!(kits.contains(&"808") && kits.contains(&"909"), "both drum machines: {kits:?}");
    for kind in [Kind::Synth, Kind::Fm, Kind::Sampled] {
        assert!(p.tracks.iter().any(|t| t.kind == kind), "a {kind:?} track");
    }
    assert!(p.tracks.iter().any(|t| !t.effects.is_empty()), "effects of their own on its tracks");
}

#[test]
fn each_section_is_heard() {
    // Without a SoundFont the strings play on the synth (instrument.rs), as a song does on a machine without one
    let p = demo::song();
    let out = render::render(&p, None);
    let frame = |beat: f64| (beats_to_secs(&p, beat) * render::SAMPLE_RATE as f64) as usize * 2;
    for s in p.extra["sections"].as_array().unwrap() {
        let (a, len) = (s["start"].as_f64().unwrap(), s["len"].as_f64().unwrap());
        let part = &out[frame(a)..frame(a + len).min(out.len())];
        let rms = (part.iter().map(|x| x * x).sum::<f32>() / part.len() as f32).sqrt();
        assert!(rms > 0.01, "{}: heard (rms {rms})", s["name"]);
    }
    let peak = out.iter().fold(0.0f32, |m, x| m.max(x.abs()));
    assert!(peak < 1.0 && peak > 0.3, "loud enough and never clipped: peak {peak}");
}
