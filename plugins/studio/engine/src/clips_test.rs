// An audio track's clips through the whole engine, as an export renders them (#5318): a clip split in two plays exactly
// as it did whole, the track's effects act on it, and mute silences it.
use crate::project::{Clip, Effect, Kind, Project, Track};
use crate::render;
use std::path::PathBuf;

fn noise_wav(dir: &std::path::Path) -> PathBuf {
    let p = dir.join("take.wav");
    let mut w = crate::wav::Writer::create(&p, 1, 48000).unwrap();
    // Noise, so any sample out of place shows
    let mut x = 12345u32;
    let samples: Vec<f32> = (0..48000)
        .map(|_| {
            x ^= x << 13;
            x ^= x >> 17;
            x ^= x << 5;
            (x as f32 / u32::MAX as f32 - 0.5) * 0.8
        })
        .collect();
    w.write(&samples).unwrap();
    w.finish().unwrap();
    p
}

fn clip(start: f64, offset: f64, len: f64) -> Clip {
    Clip { file: "take.wav".into(), start, offset, len, extra: Default::default() }
}

fn song(clips: Vec<Clip>, effects: Vec<Effect>, mute: bool) -> Project {
    let t = Track {
        id: 1,
        kind: Kind::Audio,
        volume: 1.0,
        reverb: 0.0,
        delay: 0.0,
        clips,
        effects,
        mute,
        ..Track::default()
    };
    Project { tempo: 120.0, bars: 1, tracks: vec![t], ..Project::default() }
}

fn dir() -> PathBuf {
    let d = std::env::temp_dir().join(format!(
        "nightstudio-clips-{}-{:?}",
        std::process::id(),
        std::thread::current().id()
    ));
    std::fs::create_dir_all(&d).unwrap();
    noise_wav(&d);
    d
}

#[test]
fn a_split_clip_plays_as_it_did_whole() {
    let d = dir();
    let whole = render::render_in(&song(vec![clip(1.0, 0.1, 0.8)], vec![], false), None, Some(&d));
    // Split 0.3 s in: the second piece starts 0.6 beats later (120 bpm), 0.3 s further into the file
    let (a, b) = (clip(1.0, 0.1, 0.3), clip(1.0 + 0.3 * 2.0, 0.1 + 0.3, 0.5));
    let split = render::render_in(&song(vec![a, b], vec![], false), None, Some(&d));
    let _ = std::fs::remove_dir_all(&d);
    assert_eq!(whole.len(), split.len());
    assert!(whole.iter().any(|v| v.abs() > 0.1), "the clip is heard");
    let worst = whole.iter().zip(&split).map(|(x, y)| (x - y).abs()).fold(0f32, f32::max);
    assert_eq!(worst, 0.0, "the split changed the sound");
}

#[test]
fn a_clip_is_heard_where_it_is_only_and_mute_silences_it() {
    let d = dir();
    let out = render::render_in(&song(vec![clip(1.0, 0.0, 0.5)], vec![], false), None, Some(&d));
    // Beat 1 at 120 bpm is 0.5 s: 24000 frames, stereo; 0.5 s long
    let frame = |i: usize| out[2 * i].abs().max(out[2 * i + 1].abs());
    assert!((0..24000).all(|i| frame(i) == 0.0));
    assert!((24000..48000).any(|i| frame(i) > 0.1));
    assert!((48000..out.len() / 2).all(|i| frame(i) == 0.0));
    let muted = render::render_in(&song(vec![clip(1.0, 0.0, 0.5)], vec![], true), None, Some(&d));
    let _ = std::fs::remove_dir_all(&d);
    assert!(muted.iter().all(|v| *v == 0.0));
}

#[test]
fn a_tracks_effects_act_on_its_clips() {
    let d = dir();
    let dry = render::render_in(&song(vec![clip(0.0, 0.0, 0.5)], vec![], false), None, Some(&d));
    let fx: Effect =
        serde_json::from_value(serde_json::json!({"type": "bitcrusher", "params": {"bits": 0.0, "mix": 1.0}})).unwrap();
    let wet = render::render_in(&song(vec![clip(0.0, 0.0, 0.5)], vec![fx], false), None, Some(&d));
    let _ = std::fs::remove_dir_all(&d);
    let diff = dry.iter().zip(&wet).map(|(x, y)| (x - y).abs()).fold(0f32, f32::max);
    assert!(diff > 0.01, "{diff}");
}
