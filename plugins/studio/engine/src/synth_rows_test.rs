// The synth's rows (#5364) measured. synth_rows_fixture.json is every preset (app/presets.js), a song's synth from before
// the rows and one with some knobs set: the knobs here must stand where it says, as the window's synthrows.js must too
// (app/synthrows_test.py), so both sides show the same. Each preset with every row knob set where the window shows it
// sounds the same as the preset (the knobs are where its sound is), every knob changes the sound, and the mod wheel
// and the tremolo do what they say. STUDIO_UPDATE_FIXTURE=1 writes the knobs into the fixture after a curve changed.
use crate::instrument::Instrument;
use crate::project::SynthParams;
use crate::synth::Synth;
use crate::synth_map;
use crate::synth_rows;
use serde_json::Value;

const SR: f32 = 48000.0;
const BLOCK: usize = 64;
const FIXTURE: &str = include_str!("synth_rows_fixture.json");

fn fixture() -> Vec<Value> {
    serde_json::from_str::<Value>(FIXTURE).unwrap().as_array().unwrap().clone()
}

fn params(v: &Value) -> SynthParams {
    serde_json::from_value(v.clone()).unwrap()
}

/// `p` with each row knob set to the value given
fn with(p: &SynthParams, knobs: &[(&str, f32)]) -> SynthParams {
    let mut v = serde_json::to_value(p).unwrap();
    for (k, x) in knobs {
        v[*k] = (*x).into();
    }
    params(&v)
}

/// A note held for `hold` seconds, then `tail` more, with the mod wheel at `wheel`: left and right
fn note(p: &SynthParams, key: u8, hold: f32, tail: f32, wheel: f32) -> (Vec<f32>, Vec<f32>) {
    let mut s = Synth::new(p, SR);
    s.wheel(wheel);
    let (mut l, mut r) = (Vec::new(), Vec::new());
    let (mut bl, mut br) = ([0f32; BLOCK], [0f32; BLOCK]);
    s.note_on(key, 100);
    let held = (hold * SR) as usize / BLOCK;
    for i in 0..held + (tail * SR) as usize / BLOCK {
        if i == held {
            s.note_off(key);
        }
        s.render(&mut bl, &mut br);
        l.extend_from_slice(&bl);
        r.extend_from_slice(&br);
    }
    (l, r)
}

fn rms(x: &[f32]) -> f32 {
    (x.iter().map(|v| v * v).sum::<f32>() / x.len().max(1) as f32).sqrt()
}

/// How far b is from a, in dB under a's level
fn diff_db(a: &[f32], b: &[f32]) -> f32 {
    let d: Vec<f32> = a.iter().zip(b).map(|(x, y)| x - y).collect();
    20.0 * (rms(&d).max(1e-12) / rms(a).max(1e-12)).log10()
}

#[test]
fn the_knobs_stand_where_the_fixture_says() {
    let mut all = fixture();
    let update = std::env::var("STUDIO_UPDATE_FIXTURE").is_ok();
    for e in all.iter_mut() {
        let got = synth_rows::knobs(&synth_map::map(&params(&e["synth"])));
        if update {
            e["knobs"] = got.iter().map(|(k, v)| ((*k).to_string(), Value::from(*v))).collect::<serde_json::Map<_, _>>().into();
            continue;
        }
        for (k, v) in got {
            let want = e["knobs"][k].as_f64().unwrap_or_else(|| panic!("{}: no {k} in the fixture", e["name"])) as f32;
            assert!((v - want).abs() < 1e-4, "{} {k}: {v}, the fixture {want}", e["name"]);
        }
    }
    if update {
        let path = concat!(env!("CARGO_MANIFEST_DIR"), "/src/synth_rows_fixture.json");
        // One preset a line: generated data, kept short
        let lines: Vec<String> = all.iter().map(|e| serde_json::to_string(e).unwrap()).collect();
        std::fs::write(path, format!("[\n{}\n]\n", lines.join(",\n"))).unwrap();
    }
}

#[test]
fn a_preset_with_its_knobs_set_where_they_show_sounds_the_same() {
    for e in fixture() {
        let p = params(&e["synth"]);
        let m = synth_map::map(&p);
        let set = with(&p, &synth_rows::knobs(&m));
        let (a, _) = note(&p, 57, 0.6, 0.6, 0.0);
        let (b, _) = note(&set, 57, 0.6, 0.6, 0.0);
        let d = diff_db(&a, &b);
        assert!(d < -40.0, "{}: {d:.1} dB off with its knobs set where they show", e["name"]);
    }
}

#[test]
fn every_row_knob_changes_the_sound() {
    // A plain sound with room to move every way: a held saw, some wobble to speed up or slow down
    let base = with(&SynthParams::default(), &[("ampWobble", 0.5), ("cutWobble", 0.5), ("pitchWobble", 0.5), ("toneShift", 0.8), ("widthWobble", 0.6), ("pitchBend", 0.8)]);
    // A high note, so the filter following the keys (cutFollow) is heard too
    let (a, ar) = note(&base, 84, 0.8, 0.5, 0.0);
    let m = synth_map::map(&base);
    for (k, v) in synth_rows::knobs(&m) {
        let moved = if v > 0.5 { v - 0.45 } else { v + 0.45 };
        let (b, br) = note(&with(&base, &[(k, moved)]), 84, 0.8, 0.5, 0.0);
        let d = diff_db(&a, &b).max(diff_db(&ar, &br));
        assert!(d > -30.0, "{k} {v:.2} → {moved:.2} changed the sound only {d:.1} dB");
    }
}

#[test]
fn the_mod_wheel_adds_what_it_is_set_to() {
    let p = SynthParams::default();
    let (still, _) = note(&p, 57, 0.6, 0.1, 0.0);
    for wheel in 0..3u8 {
        let q = SynthParams { wheel, ..p.clone() };
        let (none, _) = note(&q, 57, 0.6, 0.1, 0.0);
        assert!(diff_db(&still, &none) < -120.0, "wheel {wheel} down changed the sound");
        let (up, upr) = note(&q, 57, 0.6, 0.1, 1.0);
        assert!(diff_db(&still, &up) > -20.0, "wheel {wheel} up changed the sound only {:.1} dB", diff_db(&still, &up));
        if wheel == 2 {
            // Wider: the two sides differ more than they did
            let (l, r) = note(&p, 57, 0.6, 0.1, 0.0);
            assert!(diff_db(&up, &upr) > diff_db(&l, &r) + 3.0, "Wider wasn't wider");
        }
    }
}

#[test]
fn the_tremolo_swings_the_level() {
    let p = with(&SynthParams { shape: 0.5, ..SynthParams::default() }, &[("ampWobble", 1.0), ("ampSpeed", synth_rows::RATE.knob(4.0))]);
    let (l, _) = note(&p, 57, 1.5, 0.0, 0.0);
    // The held part in 20 ms windows: at full depth the loudest is far over the quietest
    let w = (0.02 * SR) as usize;
    let levels: Vec<f32> = l[(0.3 * SR) as usize..].chunks(w).map(rms).filter(|x| *x > 0.0).collect();
    let (lo, hi) = levels.iter().fold((f32::MAX, 0f32), |(a, b), x| (a.min(*x), b.max(*x)));
    assert!(20.0 * (hi / lo).log10() > 12.0, "the tremolo swung {:.1} dB", 20.0 * (hi / lo).log10());
}

#[test]
fn stopping_twice_puts_the_wheel_down() {
    // A panic (stop twice) leaves nothing on: a wheel left up would keep its vibrato on the next notes (#5364 review)
    let p = SynthParams::default();
    let (still, _) = note(&p, 57, 0.6, 0.1, 0.0);
    let mut s = Synth::new(&p, SR);
    s.wheel(1.0);
    s.all_off(true);
    let mut l = Vec::new();
    let (mut bl, mut br) = ([0f32; BLOCK], [0f32; BLOCK]);
    s.note_on(57, 100);
    let held = (0.6 * SR) as usize / BLOCK;
    for i in 0..held + (0.1 * SR) as usize / BLOCK {
        if i == held {
            s.note_off(57);
        }
        s.render(&mut bl, &mut br);
        l.extend_from_slice(&bl);
    }
    assert!(diff_db(&still, &l) < -120.0, "the wheel stayed up after stopping twice");
}

#[test]
fn the_tail_knob_reaches_the_longest_macro_tail() {
    // Shape and Length full give the macros' longest release: the Tail knob must show it, not stop short of it
    let p = SynthParams { shape: 1.0, length: 1.0, ..SynthParams::default() };
    let m = synth_map::map(&p);
    let k = synth_rows::FALL.knob(m.release);
    assert!(k < 1.0, "the tail {:.1} s is past the knob's end", m.release);
    assert!((synth_rows::FALL.at(k) / m.release - 1.0).abs() < 0.01);
}
