// The FM synth (#5289) measured: every preset the window offers (app/fm_presets.js, read here as it is) sounds and
// stays under clipping, Tone brings more high partials, a song with an FM track renders and an old song loads as it did.
use crate::fm::Fm;
use crate::instrument::Instrument;
use crate::project::{FmParams, Kind, Project};
use serde_json::Value;

const SR: f32 = 48000.0;
const BLOCK: usize = 32;
const PRESETS_JS: &str = include_str!("../../app/fm_presets.js");

/// The JSON value after `var NAME =` in the presets' file
fn js_var(name: &str) -> Value {
    let at = PRESETS_JS.find(&format!("var {name} =")).unwrap_or_else(|| panic!("no {name} in fm_presets.js"));
    let rest = PRESETS_JS[at..].split_once('=').unwrap().1;
    serde_json::Deserializer::from_str(rest)
        .into_iter::<Value>()
        .next()
        .unwrap_or_else(|| panic!("{name} in fm_presets.js isn't JSON"))
        .unwrap()
}

fn presets() -> Vec<(String, FmParams)> {
    let list = js_var("LIST");
    let list = list.as_array().expect("LIST is a list");
    assert!(list.len() >= 6, "the six presets the task asked for, at least");
    list.iter()
        .map(|p| (p["name"].as_str().unwrap().to_string(), serde_json::from_value(p["fm"].clone()).unwrap()))
        .collect()
}

/// One note held for `hold` seconds and let go, then `tail` more: the left and right channels
fn note(p: &FmParams, key: u8, hold: f32, tail: f32) -> (Vec<f32>, Vec<f32>) {
    let mut fm = Fm::new(p, SR);
    let (mut l, mut r) = (Vec::new(), Vec::new());
    let (mut bl, mut br) = ([0f32; BLOCK], [0f32; BLOCK]);
    fm.note_on(key, 100);
    let held = (hold * SR) as usize / BLOCK;
    for i in 0..held + (tail * SR) as usize / BLOCK {
        if i == held {
            fm.note_off(key);
        }
        fm.render(&mut bl, &mut br);
        l.extend_from_slice(&bl);
        r.extend_from_slice(&br);
    }
    (l, r)
}

fn rms(x: &[f32]) -> f32 {
    (x.iter().map(|v| v * v).sum::<f32>() / x.len().max(1) as f32).sqrt()
}

/// How bright a sound is: the energy of its slope against its own, which grows with the square of each partial's
/// frequency (a mean-square frequency, as a fraction of the sample rate)
fn brightness(x: &[f32]) -> f32 {
    let slope: f32 = x.windows(2).map(|w| (w[1] - w[0]).powi(2)).sum();
    let level: f32 = x.iter().map(|v| v * v).sum();
    slope / level.max(1e-12)
}

#[test]
fn the_window_and_the_engine_agree_on_the_defaults() {
    let d: FmParams = serde_json::from_value(js_var("DEFAULTS")).unwrap();
    assert_eq!(d, FmParams::default());
}

#[test]
fn every_preset_sounds_and_stays_under_clipping() {
    for (name, p) in presets() {
        let (l, r) = note(&p, 60, 1.0, 9.0);
        let first = (0.5 * SR) as usize;
        let peak = l.iter().chain(&r).fold(0f32, |m, v| m.max(v.abs()));
        assert!(l.iter().chain(&r).all(|v| v.is_finite()), "{name}: a sample isn't a number");
        assert!(rms(&l[..first]) > 0.02 && rms(&r[..first]) > 0.02, "{name}: too quiet ({})", rms(&l[..first]));
        assert!(peak < 0.9, "{name}: peaks at {peak}");
        let end = &l[l.len() - BLOCK * 10..];
        assert!(end.iter().all(|v| v.abs() < 1e-3), "{name}: still sounding 9 s after it was let go");
    }
}

#[test]
fn tone_brings_more_high_partials() {
    // A held note, without the stereo detune or wobble, measured over its first half second
    let at = |tone: f32| {
        let p = FmParams { tone, width: 0.0, motion: 0.0, shape: 0.5, ..FmParams::default() };
        brightness(&note(&p, 48, 0.6, 0.0).0[..(0.5 * SR) as usize])
    };
    let steps: Vec<f32> = [0.0, 0.25, 0.5, 0.75, 1.0].iter().map(|&t| at(t)).collect();
    for w in steps.windows(2) {
        assert!(w[1] > w[0] * 1.15, "Tone up didn't brighten it: {steps:?}");
    }
    assert!(steps[4] > steps[0] * 5.0, "Tone's whole turn changes too little: {steps:?}");
}

#[test]
fn a_struck_sound_darkens_as_it_rings() {
    // The E-piano's brightness dies sooner than its loudness, as a struck tine's does
    let p = FmParams { width: 0.0, motion: 0.0, ..FmParams::default() };
    let (l, _) = note(&p, 60, 2.0, 0.0);
    let s = (0.1 * SR) as usize;
    let (early, late) = (brightness(&l[..s]), brightness(&l[(1.5 * SR) as usize..][..s]));
    assert!(late < early * 0.7, "early {early}, late {late}");
}

#[test]
fn a_song_with_an_fm_track_renders_and_an_old_song_loads_as_before() {
    let song: Project = serde_json::from_value(serde_json::json!({
        "tempo": 120, "bars": 1, "beatsPerBar": 4,
        "tracks": [
            { "id": 1, "kind": "fm", "fm": { "bell": 0.9, "tone": 0.45 },
              "notes": [{ "t": 0, "len": 1, "key": 72, "vel": 100 }] },
            { "id": 2, "kind": "synth", "synth": { "wave": 0.2 }, "notes": [] }
        ]
    }))
    .unwrap();
    assert_eq!(song.tracks[0].kind, Kind::Fm);
    assert_eq!(song.tracks[0].fm, FmParams { bell: 0.9, tone: 0.45, ..FmParams::default() });
    // Saved and read back, it is the same
    let again: Project = serde_json::from_str(&serde_json::to_string(&song).unwrap()).unwrap();
    assert_eq!(again.tracks[0].fm, song.tracks[0].fm);
    // A song from before FM: no `fm` anywhere, its tracks as they were
    assert_eq!(song.tracks[1].kind, Kind::Synth);
    assert_eq!(song.tracks[1].synth.wave, 0.2);

    let out = crate::render::render(&song, None);
    let peak = out.iter().fold(0f32, |m, v| m.max(v.abs()));
    assert!(peak > 0.05 && peak < 1.0, "the export's peak: {peak}");
}

#[test]
fn every_preset_sets_every_control_the_window_compares() {
    let macros = js_var("MACROS");
    for p in js_var("LIST").as_array().unwrap() {
        for m in macros.as_array().unwrap() {
            assert!(p["fm"][m.as_str().unwrap()].is_number(), "{} leaves out {m}", p["name"]);
        }
    }
}
