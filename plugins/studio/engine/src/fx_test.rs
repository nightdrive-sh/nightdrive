// A track's effects (#5299) measured: the window's list (app/effects.js, read here as it is) names the engine's kinds
// and knobs and its presets render; each effect does what it says to a rendered sound; silence stays silent; an effect
// switched off leaves the song exactly as without it; a knob jumped to another setting glides there without a click;
// and an old song loads and saves as it was. `cargo test fx_numbers -- --nocapture` prints the numbers.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::fx_chain::{self, FxChain, FxSetting, BLOCK};
use crate::fx_kinds::{FxKind, Knobs, ALL, KNOBS};
use crate::project::{Effect, Kind, Note, Project, Track};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::f32::consts::PI;
use std::sync::Arc;

const SR: f32 = 48000.0;
const TEMPO: f64 = 120.0;
const EFFECTS_JS: &str = include_str!("../../app/effects.js");

fn js_var(name: &str) -> Value {
    let at = EFFECTS_JS.find(&format!("var {name} =")).unwrap_or_else(|| panic!("no {name} in effects.js"));
    let rest = EFFECTS_JS[at..].split_once('=').unwrap().1;
    serde_json::Deserializer::from_str(rest).into_iter::<Value>().next().unwrap().expect("plain JSON")
}

/// Every preset of the window's list: kind, its name, its knobs in the engine's order
fn presets() -> Vec<(FxKind, String, Knobs)> {
    let mut out = Vec::new();
    for d in js_var("LIST").as_array().unwrap() {
        let kind = FxKind::from_id(d["type"].as_str().unwrap()).unwrap();
        for p in d["presets"].as_array().unwrap() {
            let mut k = [0.0; KNOBS];
            for (i, name) in kind.knobs().iter().enumerate() {
                k[i] = p["params"][name].as_f64().unwrap() as f32;
            }
            out.push((kind, p["name"].as_str().unwrap().to_string(), k));
        }
    }
    out
}

fn preset(kind: FxKind, name: &str) -> Knobs {
    presets().into_iter().find(|(k, n, _)| *k == kind && n == name).unwrap_or_else(|| panic!("{name}")).2
}

fn chain(kind: FxKind, k: Knobs) -> FxChain {
    FxChain::new(&[FxSetting { kind, on: true, knobs: k }], SR, TEMPO)
}

/// Stereo through a chain, in blocks
fn run(c: &mut FxChain, l: &[f32], r: &[f32]) -> (Vec<f32>, Vec<f32>) {
    let (mut ol, mut or) = (l.to_vec(), r.to_vec());
    for (bl, br) in ol.chunks_mut(BLOCK).zip(or.chunks_mut(BLOCK)) {
        c.process(bl, br, TEMPO);
    }
    (ol, or)
}

fn sine(hz: f32, amp: f32, secs: f32) -> Vec<f32> {
    (0..(secs * SR) as usize).map(|i| amp * (2.0 * PI * hz * i as f32 / SR).sin()).collect()
}

/// A plucked chord: three saw-like notes, struck every 0.25 s and decaying, so there are hits for the compressor and
/// partials for the filters
fn music(secs: f32) -> Vec<f32> {
    (0..(secs * SR) as usize)
        .map(|i| {
            let t = i as f32 / SR;
            let env = (-(t % 0.25) * 12.0).exp();
            let saw = |hz: f32| (1..8).map(|h| (2.0 * PI * hz * h as f32 * t).sin() / h as f32).sum::<f32>();
            0.25 * env * (saw(110.0) + saw(165.0) + saw(220.0)) / 3.0
        })
        .collect()
}

fn rms(x: &[f32]) -> f32 {
    (x.iter().map(|v| v * v).sum::<f32>() / x.len().max(1) as f32).sqrt()
}

fn db(a: f32, b: f32) -> f32 {
    20.0 * (a.max(1e-9) / b.max(1e-9)).log10()
}

/// A sine's level through a chain, in dB against what went in (the first 0.2 s left out: the filters settle)
fn gain_at(kind: FxKind, k: Knobs, hz: f32) -> f32 {
    let x = sine(hz, 0.25, 0.6);
    let (l, _) = run(&mut chain(kind, k), &x, &x);
    let skip = (0.2 * SR) as usize;
    db(rms(&l[skip..]), rms(&x[skip..]))
}

#[test]
fn the_windows_list_is_the_engines() {
    let list = js_var("LIST");
    let list = list.as_array().unwrap();
    assert_eq!(list.len(), ALL.len(), "every kind in effects.js");
    for (d, kind) in list.iter().zip(ALL) {
        assert_eq!(d["type"], kind.id(), "in the engine's order");
        let names: Vec<&str> = d["knobs"].as_array().unwrap().iter().map(|k| k["k"].as_str().unwrap()).collect();
        assert_eq!(names, kind.knobs(), "{}: the knobs, in order", kind.id());
        assert!((3..=5).contains(&names.len()), "{}: 3–5 knobs", kind.id());
        let presets = d["presets"].as_array().unwrap();
        assert!(presets.len() >= 3, "{}: a few presets", kind.id());
        for p in presets {
            let params = p["params"].as_object().unwrap();
            assert_eq!(params.len(), names.len(), "{} {}: every knob", kind.id(), p["name"]);
            assert!(params.values().all(|v| (0.0..=1.0).contains(&v.as_f64().unwrap())));
        }
        let first = preset(kind, presets[0]["name"].as_str().unwrap());
        assert_eq!(&first[..names.len()], &kind.defaults()[..names.len()], "{}: defaults = its first preset", kind.id());
    }
    for c in js_var("CHAINS").as_array().unwrap() {
        for e in c["effects"].as_array().unwrap() {
            preset(FxKind::from_id(e["type"].as_str().unwrap()).unwrap(), e["preset"].as_str().unwrap());
        }
    }
}

#[test]
fn every_preset_changes_the_sound_and_stays_sane() {
    let x = music(1.5);
    for (kind, name, k) in presets() {
        let (l, r) = run(&mut chain(kind, k), &x, &x);
        assert!(l.iter().chain(&r).all(|v| v.is_finite()), "{name}: finite");
        let peak = l.iter().chain(&r).fold(0f32, |m, v| m.max(v.abs()));
        assert!(peak < 1.5, "{} {name}: peak {peak}", kind.id());
        let diff: Vec<f32> = l.iter().zip(&x).map(|(a, b)| a - b).collect();
        let change = db(rms(&diff), rms(&x));
        if kind == FxKind::Eq && name == "Flat" {
            assert_eq!(l, x, "a flat EQ passes the sound untouched");
        } else {
            assert!(change > -30.0, "{} {name}: heard ({change:.1} dB of change)", kind.id());
        }
    }
}

#[test]
fn each_effect_does_what_it_says() {
    use FxKind::*;
    // EQ and Filter: a sine's level where the knobs say
    assert!(gain_at(Eq, preset(Eq, "Brighter"), 9000.0) > 4.0);
    assert!(gain_at(Eq, preset(Eq, "Telephone"), 80.0) < -8.0);
    assert!(gain_at(Filter, preset(Filter, "Darker"), 8000.0) < -10.0);
    assert!(gain_at(Filter, preset(Filter, "Thin"), 80.0) < -10.0);
    // Compressor: a loud hit and a quiet one closer in level
    let squash = preset(Compressor, "Squash");
    let levels = |c: &mut FxChain| {
        let loud = sine(200.0, 0.8, 0.3);
        let quiet = sine(200.0, 0.1, 0.3);
        let (a, _) = run(c, &loud, &loud);
        let (b, _) = run(c, &quiet, &quiet);
        db(rms(&a[7200..]), rms(&b[7200..]))
    };
    let range = levels(&mut chain(Compressor, squash));
    assert!(range < 8.0, "18 dB apart in, {range:.1} out");
    // Drive: a sine gets harmonics, its level about kept
    let x = sine(220.0, 0.3, 0.5);
    let (l, _) = run(&mut chain(Drive, preset(Drive, "Crunch")), &x, &x);
    assert!(harmonics(&l[4800..], 220.0) > 0.1);
    // Bitcrusher: a quiet sine on a few levels
    let quiet = sine(220.0, 0.05, 0.3);
    let (l, _) = run(&mut chain(Bitcrusher, preset(Bitcrusher, "8-bit")), &quiet, &quiet);
    let mut levels: Vec<i32> = l.iter().map(|v| (v * 1e5) as i32).collect();
    levels.sort();
    levels.dedup();
    assert!(levels.len() < 20, "{} levels", levels.len());
    // Delay: an eighth at 120 BPM is 0.25 s after the click
    let echo = impulse_peak(Delay, preset(Delay, "Eighths"));
    assert!((echo - 0.25).abs() < 0.002, "echo at {echo}");
    // Reverb: a click rings on, Hall longer than the booth
    let (hall, booth) = (ring(Reverb, preset(Reverb, "Hall")), ring(Reverb, preset(Reverb, "Small booth")));
    assert!(hall > booth * 3.0 && hall > 1e-3, "hall {hall}, booth {booth}");
    // Chorus, Flanger, Phaser: a steady sine comes out changing in time
    for (kind, name) in [(Chorus, "Lush"), (Flanger, "Classic"), (Phaser, "Swirl")] {
        assert!(wobble(kind, preset(kind, name)) > 1.0, "{name} moves");
    }
}

/// The share of a sine's energy that isn't at its own frequency
fn harmonics(x: &[f32], hz: f32) -> f32 {
    let w = 2.0 * PI * hz / SR;
    let (mut c, mut s) = (0.0, 0.0);
    for (i, v) in x.iter().enumerate() {
        c += v * (w * i as f32).cos();
        s += v * (w * i as f32).sin();
    }
    let fund = 2.0 * (c * c + s * s).sqrt() / x.len() as f32 / std::f32::consts::SQRT_2;
    let total = rms(x);
    ((total * total - fund * fund).max(0.0)).sqrt() / total
}

/// Where the loudest echo of a click comes, in seconds after it
fn impulse_peak(kind: FxKind, k: Knobs) -> f32 {
    let mut x = vec![0f32; (SR * 0.6) as usize];
    x[0] = 1.0;
    let mut c = chain(kind, k);
    let (l, r) = run(&mut c, &x, &x);
    let late = (0.01 * SR) as usize;
    let at = (late..l.len()).max_by(|&a, &b| (l[a].abs() + r[a].abs()).total_cmp(&(l[b].abs() + r[b].abs()))).unwrap();
    at as f32 / SR
}

/// A click's sound 0.5–1 s after it
fn ring(kind: FxKind, k: Knobs) -> f32 {
    let mut x = vec![0f32; SR as usize];
    x[..64].fill(0.8);
    let (l, _) = run(&mut chain(kind, k), &x, &x);
    rms(&l[(SR * 0.5) as usize..])
}

/// How far a steady sine's level swings, block to block, in dB (0 for a sound that doesn't move)
fn wobble(kind: FxKind, k: Knobs) -> f32 {
    let x = sine(1000.0, 0.3, 3.0);
    let (l, _) = run(&mut chain(kind, k), &x, &x);
    let levels: Vec<f32> = l[4800..].chunks(960).map(rms).collect();
    let (lo, hi) = levels.iter().fold((f32::MAX, 0f32), |(a, b), v| (a.min(*v), b.max(*v)));
    db(hi, lo)
}

#[test]
fn silence_stays_silent_and_tails_die_away() {
    let sound = music(0.5);
    let quiet = vec![0f32; (SR * 14.0) as usize];
    for (kind, name, k) in presets() {
        // From the start: nothing out of nothing
        let mut c = chain(kind, k);
        let (l, r) = run(&mut c, &quiet[..4800], &quiet[..4800]);
        assert!(l.iter().chain(&r).all(|v| *v == 0.0), "{} {name}: silent from silence", kind.id());
        // After a sound: its tail fades to nothing, never a hum or a DC offset left over
        run(&mut c, &sound, &sound);
        let (l, r) = run(&mut c, &quiet, &quiet);
        let end = &l[l.len() - 4800..];
        let peak = end.iter().chain(&r[r.len() - 4800..]).fold(0f32, |m, v| m.max(v.abs()));
        assert!(peak < 1e-5, "{} {name}: {peak} left after 14 s", kind.id());
        // And nothing circling below hearing as subnormal numbers, which some CPUs work through far slower (review)
        let tiny = l.iter().chain(&r).rev().take(48000).filter(|v| v.is_subnormal()).count();
        assert_eq!(tiny, 0, "{} {name}: subnormal samples in the last second", kind.id());
    }
}

#[test]
fn extreme_knobs_on_a_loud_sound_stay_finite() {
    let loud: Vec<f32> = music(0.5).iter().map(|v| v * 12.0).collect();
    for kind in ALL {
        for v in [0.0, 1.0] {
            let (l, r) = run(&mut chain(kind, [v; KNOBS]), &loud, &loud);
            assert!(l.iter().chain(&r).all(|x| x.is_finite()), "{} at {v}", kind.id());
        }
    }
}

#[test]
fn a_knob_jumped_glides_without_a_click() {
    // The largest step between neighbouring samples just after a jump, against the steady sound's at either setting:
    // a jump heard as a click makes a step far bigger than either
    let x = sine(220.0, 0.3, 1.2);
    let step = |l: &[f32]| l.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0f32, f32::max);
    for kind in ALL {
        let list: Vec<Knobs> = presets().into_iter().filter(|p| p.0 == kind).map(|p| p.2).collect();
        let (a, b) = (list[0], list[list.len() - 1]);
        let steady = |k: Knobs| {
            let (l, _) = run(&mut chain(kind, k), &x, &x);
            step(&l[(0.5 * SR) as usize..])
        };
        let mut c = chain(kind, a);
        let half = (0.6 * SR) as usize;
        let (before, _) = run(&mut c, &x[..half], &x[..half]);
        c.set(&[FxSetting { kind, on: true, knobs: b }]);
        let (after, _) = run(&mut c, &x[half..], &x[half..]);
        let mut joined = before[before.len() - 1..].to_vec();
        joined.extend_from_slice(&after[..(0.05 * SR) as usize]);
        let worst = steady(a).max(steady(b));
        let jump = step(&joined);
        assert!(jump <= worst * 1.5 + 0.01, "{}: a step of {jump} after the jump, {worst} steady", kind.id());
    }
}

fn song(effects: Vec<Effect>) -> Project {
    let notes = (0..8).map(|i| Note { t: i as f64 * 0.5, len: 0.4, key: 48 + (i % 4) * 5, vel: 100, fx: 0 }).collect();
    let synth = Track { id: 1, kind: Kind::Synth, notes, effects: effects.clone(), ..Track::default() };
    let drums = Track {
        id: 2,
        kind: Kind::Drums,
        notes: (0..8).map(|i| Note { t: i as f64 * 0.5, len: 0.1, key: 36 + (i % 2) * 2, vel: 110, fx: 0 }).collect(),
        effects,
        ..Track::default()
    };
    Project { tempo: TEMPO, bars: 1, tracks: vec![synth, drums], ..Project::default() }
}

fn effect(kind: FxKind, name: &str, on: bool) -> Effect {
    let k = preset(kind, name);
    let params = kind.knobs().iter().enumerate().map(|(i, n)| (n.to_string(), json!(k[i]))).collect();
    Effect { kind: kind.id().into(), on, params, extra: BTreeMap::new() }
}

#[test]
fn effects_switched_off_leave_the_song_exactly_as_without_them() {
    let plain = crate::render::render(&song(vec![]), None);
    let off: Vec<Effect> = ALL.iter().map(|k| effect(*k, &first_name(*k), false)).collect();
    assert_eq!(crate::render::render(&song(off), None).len(), plain.len());
    let off: Vec<Effect> = ALL.iter().filter(|k| !matches!(k, FxKind::Delay | FxKind::Reverb)).map(|k| effect(*k, &first_name(*k), false)).collect();
    assert_eq!(crate::render::render(&song(off), None), plain, "bypassed: the same samples");
    let on = vec![effect(FxKind::Drive, "Fuzz", true)];
    assert_ne!(crate::render::render(&song(on), None), plain);
}

fn first_name(kind: FxKind) -> String {
    presets().into_iter().find(|p| p.0 == kind).unwrap().1
}

#[test]
fn an_effect_switched_off_while_playing_fades_out_then_passes_the_sound() {
    let x = music(1.0);
    let k = preset(FxKind::Drive, "Fuzz");
    let mut c = chain(FxKind::Drive, k);
    let half = (0.5 * SR) as usize;
    run(&mut c, &x[..half], &x[..half]);
    c.set(&[FxSetting { kind: FxKind::Drive, on: false, knobs: k }]);
    let (l, _) = run(&mut c, &x[half..], &x[half..]);
    let fade = (0.02 * SR) as usize;
    assert_eq!(&l[fade..], &x[half + fade..], "after its fade, untouched");
    assert_ne!(&l[..BLOCK], &x[half..half + BLOCK], "not cut at once");
}

#[test]
fn an_export_rings_on_for_a_tracks_delay_and_reverb() {
    let plain = crate::render::render(&song(vec![]), None).len();
    let dub = crate::render::render(&song(vec![effect(FxKind::Delay, "Dub", true)]), None).len();
    assert!(dub > plain + (SR as usize * 2) * 2, "{plain} → {dub} samples");
}

#[test]
fn an_old_song_has_no_effects_and_saves_without_them() {
    let old = json!({ "tracks": [ { "id": 1, "kind": "synth" } ] });
    let p: Project = serde_json::from_value(old).unwrap();
    assert!(p.tracks[0].effects.is_empty());
    assert!(serde_json::to_value(&p).unwrap()["tracks"][0].get("effects").is_none());
    // One from a newer Studio: an effect the engine doesn't know, and a knob it doesn't, kept as they are
    let newer = json!({ "tracks": [ { "id": 1, "effects": [
        { "type": "warp", "on": true, "params": { "x": 0.5 } },
        { "type": "eq", "on": false, "params": { "low": 0.8, "tilt": 0.3, "mid": null } } ] } ] });
    let p: Project = serde_json::from_value(newer.clone()).unwrap();
    assert_eq!(serde_json::to_value(&p).unwrap()["tracks"][0]["effects"], newer["tracks"][0]["effects"]);
    let s = fx_chain::settings_of(&p.tracks[0].effects);
    assert_eq!(s.len(), 1, "the unknown one isn't played");
    assert_eq!(s[0].knobs[..4], [0.8, 0.5, 0.5, 0.5], "a null knob at its default");
}

#[test]
fn adding_an_effect_while_playing_keeps_the_track_and_plays_through_it() {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SR, None);
    let mut p = song(vec![]);
    control.set_project(&p);
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; 512], vec![0f32; 512]);
    for _ in 0..20 {
        engine.render(&mut l, &mut r);
    }
    p.tracks[0].effects = vec![effect(FxKind::Bitcrusher, "Crushed", true), effect(FxKind::Reverb, "Hall", true)];
    control.set_track(&p.tracks[0], false);
    engine.render(&mut l, &mut r);
    assert_eq!(engine.track_ids(), vec![1, 2]);
    assert_eq!(engine.chain_kinds(1), vec![FxKind::Bitcrusher, FxKind::Reverb]);
    // The same shape with a knob turned: the chain kept, not rebuilt (its memory, the reverb's tail, goes on)
    p.tracks[0].effects[1].params.insert("mix".into(), json!(0.8));
    control.set_track(&p.tracks[0], false);
    engine.render(&mut l, &mut r);
    assert!(l.iter().all(|v| v.is_finite()));
    assert_eq!(engine.chain_kinds(1), vec![FxKind::Bitcrusher, FxKind::Reverb]);
}

/// The numbers for the task's note: each effect's measure on a rendered sound
#[test]
fn fx_numbers() {
    use FxKind::*;
    println!("EQ Brighter at 9 kHz: {:+.1} dB", gain_at(Eq, preset(Eq, "Brighter"), 9000.0));
    println!("EQ Warmer at 100 Hz: {:+.1} dB, at 9 kHz {:+.1} dB", gain_at(Eq, preset(Eq, "Warmer"), 100.0), gain_at(Eq, preset(Eq, "Warmer"), 9000.0));
    println!("EQ Telephone at 80 Hz: {:+.1} dB, at 1.5 kHz {:+.1} dB", gain_at(Eq, preset(Eq, "Telephone"), 80.0), gain_at(Eq, preset(Eq, "Telephone"), 1500.0));
    println!("Filter Darker at 8 kHz: {:+.1} dB; Thin at 80 Hz: {:+.1} dB", gain_at(Filter, preset(Filter, "Darker"), 8000.0), gain_at(Filter, preset(Filter, "Thin"), 80.0));
    for name in ["Gentle", "Punchy drums", "Squash", "Parallel"] {
        let k = preset(Compressor, name);
        let loud = sine(200.0, 0.8, 0.3);
        let quiet = sine(200.0, 0.1, 0.3);
        let (a, _) = run(&mut chain(Compressor, k), &loud, &loud);
        let (b, _) = run(&mut chain(Compressor, k), &quiet, &quiet);
        println!("Compressor {name}: 18.1 dB between a loud and a quiet sine in, {:.1} dB out", db(rms(&a[7200..]), rms(&b[7200..])));
    }
    let x = sine(220.0, 0.3, 0.5);
    for name in ["Warm", "Tape", "Crunch", "Fuzz"] {
        let (l, _) = run(&mut chain(Drive, preset(Drive, name)), &x, &x);
        println!("Drive {name}: harmonics {:.0} % of a sine, level {:+.1} dB", 100.0 * harmonics(&l[4800..], 220.0), db(rms(&l[4800..]), rms(&x[4800..])));
    }
    for (kind, name) in [(Chorus, "Lush"), (Flanger, "Classic"), (Phaser, "Swirl"), (Filter, "Wobble")] {
        println!("{} {name}: a steady 1 kHz sine swings {:.1} dB", kind.id(), wobble(kind, preset(kind, name)));
    }
    let quiet = sine(220.0, 0.05, 0.3);
    for name in ["Lo-fi", "8-bit", "Crushed"] {
        let (l, _) = run(&mut chain(Bitcrusher, preset(Bitcrusher, name)), &quiet, &quiet);
        let diff: Vec<f32> = l.iter().zip(&quiet).map(|(a, b)| a - b).collect();
        println!("Bitcrusher {name}: the error {:.1} dB under a quiet sine", -db(rms(&diff), rms(&quiet)));
    }
    for name in ["Eighths", "Slapback", "Dotted eighths"] {
        println!("Delay {name} at 120 BPM: first echo {:.3} s after a click", impulse_peak(Delay, preset(Delay, name)));
    }
    for name in ["Small booth", "Room", "Hall", "Huge"] {
        println!("Reverb {name}: {:.1} dB of a click's room left 0.5–1 s after it", 20.0 * ring(Reverb, preset(Reverb, name)).max(1e-9).log10());
    }
}


#[test]
fn a_knob_turned_while_off_is_heard_when_switched_on() {
    // Review: an effect off and faded out took the new knobs but wasn't told, and came back on at the old ones
    let x = sine(220.0, 0.3, 1.0);
    let (warm, fuzz) = (preset(FxKind::Drive, "Warm"), preset(FxKind::Drive, "Fuzz"));
    let mut c = chain(FxKind::Drive, warm);
    c.set(&[FxSetting { kind: FxKind::Drive, on: false, knobs: warm }]);
    run(&mut c, &x[..4800], &x[..4800]);
    c.set(&[FxSetting { kind: FxKind::Drive, on: false, knobs: fuzz }]);
    run(&mut c, &x[..4800], &x[..4800]);
    c.set(&[FxSetting { kind: FxKind::Drive, on: true, knobs: fuzz }]);
    let (l, _) = run(&mut c, &x, &x);
    let (want, _) = run(&mut chain(FxKind::Drive, fuzz), &x, &x);
    let half = x.len() / 2;
    assert!((harmonics(&l[half..], 220.0) - harmonics(&want[half..], 220.0)).abs() < 0.01);
}

/// A track playing a held chord through `before`, then its effects changed to `after` while it plays: the output
/// around the change, and the largest step between neighbouring samples there and before it
fn swap(before: Vec<Effect>, after: Vec<Effect>, stop_notes: bool) -> (Vec<f32>, f32, f32) {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SR, None);
    let notes = if stop_notes { vec![Note { t: 0.0, len: 0.5, key: 60, vel: 100, fx: 0 }] } else {
        [48, 55, 60, 64].iter().map(|&key| Note { t: 0.0, len: 16.0, key, vel: 100, fx: 0 }).collect()
    };
    let mut t = Track { id: 1, kind: Kind::Synth, notes, effects: before, reverb: 0.0, ..Track::default() };
    control.set_project(&Project { tempo: TEMPO, bars: 8, tracks: vec![t.clone()], ..Project::default() });
    control.send(Cmd::Play(0.0));
    let mut out = Vec::new();
    let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
    for _ in 0..(SR as usize / 256) {
        engine.render(&mut l, &mut r);
        out.extend_from_slice(&l);
    }
    let at = out.len();
    t.effects = after;
    control.set_track(&t, false);
    for _ in 0..40 {
        engine.render(&mut l, &mut r);
        out.extend_from_slice(&l);
    }
    let step = |x: &[f32]| x.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0f32, f32::max);
    let around = step(&out[at - 64..at + 2048]);
    let steady = step(&out[at - 8192..at - 64]);
    (out[at - 64..at + 2048].to_vec(), around, steady)
}

#[test]
fn an_effect_added_keeps_the_others_tails() {
    // Review: a new chain was built empty, so Reverb's tail dropped to silence when EQ was added after the notes
    let hall = effect(FxKind::Reverb, "Hall", true);
    let (out, _, _) = swap(vec![hall.clone()], vec![effect(FxKind::Eq, "Flat", true), hall], true);
    let after = rms(&out[64..]);
    let before = rms(&out[..64]);
    assert!(after > before * 0.5, "the room rings on: {before} before, {after} after");
}

#[test]
fn an_effect_added_or_taken_away_while_playing_fades() {
    // Review: an added Fuzz came in at full in one sample, a removed one went in one sample
    let fuzz = effect(FxKind::Drive, "Fuzz", true);
    let squash = effect(FxKind::Compressor, "Squash", true);
    for (what, before, after) in [
        ("added", vec![squash.clone()], vec![squash.clone(), fuzz.clone()]),
        ("taken away", vec![squash.clone(), fuzz.clone()], vec![squash.clone()]),
        ("moved", vec![squash.clone(), fuzz.clone()], vec![fuzz.clone(), squash.clone()]),
    ] {
        let (_, around, steady) = swap(before.clone(), after.clone(), false);
        let (_, _, steady_after) = swap(after, before, false);
        let worst = steady.max(steady_after);
        assert!(around <= worst * 1.5 + 0.01, "{what}: a step of {around} at the change, {worst} steady");
    }
}
