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

// A take pressed just before the loop comes round (review): a block captured before the wrap but placed by a reading from
// after it would land a whole loop early. The clock says the stretch heard now began at the wrap, so it starts no take.
#[test]
fn a_loop_coming_round_starts_a_new_stretch() {
    use crate::engine::{self, Cmd, Engine, Shared};
    use std::sync::Arc;
    let (ce, ee) = engine::link();
    let shared = Arc::new(Shared::default());
    let mut e = Engine::new(48000.0, ee, shared.clone());
    let mut control = crate::control::Control::new(ce, 48000.0, None);
    // 120 bpm, a one-bar loop (2 s); play from 0.2 s before its end
    let mut p = song(vec![], vec![], false);
    p.loop_start = 0.0;
    p.loop_end = 4.0;
    control.set_project(&p);
    control.send(Cmd::Play(3.6));
    let (mut l, mut r) = (vec![0f32; 7200], vec![0f32; 7200]);
    e.render_at(&mut l, &mut r, Some(1_000_000_000));
    assert_eq!(shared.clock.read().unwrap().from_ns, 1_000_000_000, "heard from the play");
    // 0.15 s a call: the second comes round 0.05 s in, heard at 1.2 s; the third's reading says so
    e.render_at(&mut l, &mut r, Some(1_150_000_000));
    e.render_at(&mut l, &mut r, Some(1_300_000_000));
    let c = shared.clock.read().unwrap();
    assert!((c.from_ns as i64 - 1_200_000_000).abs() < 1_000_000, "{}", c.from_ns);
    assert!(c.beat < 1.0, "{}", c.beat);
}
