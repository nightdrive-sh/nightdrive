// A track's effects skipped once their input has gone quiet (#5324, fx_chain.rs): every preset of every kind goes
// idle in a long silence after its tail, and sounds the same as the chain run all through, its tail, and a sound after
// the silence (an LFO's sweep where it would have been) included; a knob turned while it is quiet is run through.
// `cargo test skip_numbers -- --nocapture` prints how far each preset's sound is from the chain run all through.
use crate::fx_chain::{self, FxChain, FxSetting, BLOCK};
use crate::fx_kinds::{FxKind, Knobs, ALL};
use std::f32::consts::PI;

const SR: f32 = 48000.0;
const TEMPO: f64 = 120.0;
/// The most a skipped chain's sound may differ from the chain run all through: −80 dB of a full-scale sound
const SAME: f32 = 1e-4;

/// A chord with a click at its start, as a note is, `secs` long
fn sound(secs: f32) -> Vec<f32> {
    (0..(secs * SR) as usize)
        .map(|i| {
            let t = i as f32 / SR;
            let env = (-t * 3.0).exp();
            env * 0.25 * [220.0, 277.2, 329.6, 1760.0].iter().map(|f| (2.0 * PI * f * t).sin()).sum::<f32>()
        })
        .collect()
}

struct Played {
    l: Vec<f32>,
    r: Vec<f32>,
    /// Blocks skipped
    idle: usize,
}

/// The input through the chain a block at a time; `turn` sets new knobs at that sample, if any
fn play(settings: &[FxSetting], skips: bool, input: &[f32], turn: Option<(usize, &[FxSetting])>) -> Played {
    let mut c = FxChain::new(settings, SR, TEMPO);
    c.skips = skips;
    let (mut l, mut r) = (input.to_vec(), input.iter().map(|x| -0.5 * x).collect::<Vec<_>>());
    let mut idle = 0;
    for (b, (bl, br)) in l.chunks_mut(BLOCK).zip(r.chunks_mut(BLOCK)).enumerate() {
        if let Some((at, s)) = turn {
            if b * BLOCK == at {
                c.set(s);
            }
        }
        c.process(bl, br, TEMPO);
        idle += c.idle() as usize;
    }
    Played { l, r, idle }
}

fn diff(a: &Played, b: &Played) -> f32 {
    a.l.iter().zip(&b.l).chain(a.r.iter().zip(&b.r)).fold(0.0, |m, (x, y)| m.max((x - y).abs()))
}

/// A sound, a silence longer than the chain's tails, the sound again
fn song(s: &[FxSetting]) -> (Vec<f32>, usize) {
    let quiet = ((fx_chain::quiet_secs(s, TEMPO) + 3.0) * SR as f64) as usize / BLOCK * BLOCK;
    let mut x = sound(0.5);
    x.resize(x.len() / BLOCK * BLOCK, 0.0);
    let back = x.len() + quiet;
    x.resize(back, 0.0);
    x.extend(sound(0.5));
    (x, back)
}

fn presets() -> Vec<(FxKind, Knobs)> {
    let js = include_str!("../../app/effects.js");
    let at = js.find("var LIST =").unwrap();
    let rest = js[at..].split_once('=').unwrap().1;
    let list: serde_json::Value = serde_json::Deserializer::from_str(rest).into_iter().next().unwrap().unwrap();
    let mut out = Vec::new();
    for d in list.as_array().unwrap() {
        let kind = FxKind::from_id(d["type"].as_str().unwrap()).unwrap();
        for p in d["presets"].as_array().unwrap() {
            let mut k = kind.defaults();
            for (i, name) in kind.knobs().iter().enumerate() {
                k[i] = p["params"][name].as_f64().unwrap() as f32;
            }
            out.push((kind, k));
        }
    }
    out
}

#[test]
fn every_preset_goes_idle_after_its_tail_and_sounds_the_same() {
    for (kind, k) in presets() {
        let s = [FxSetting { kind, on: true, knobs: k }];
        let (x, _) = song(&s);
        let (skipped, whole) = (play(&s, true, &x, None), play(&s, false, &x, None));
        assert!(skipped.idle > 0, "{kind:?} {k:?} never went idle");
        assert_eq!(whole.idle, 0);
        let d = diff(&skipped, &whole);
        assert!(d <= SAME, "{kind:?} {k:?}: {d} from the chain run all through");
    }
}

#[test]
fn a_chain_runs_until_its_tail_has_rung_out() {
    // A long Delay: its echoes come well after the input stops, and the chain runs through them all
    let k = [0.8, 0.85, 0.6, 0.5, 0.5];
    let s = [FxSetting { kind: FxKind::Delay, on: true, knobs: k }];
    let tail = fx_chain::quiet_secs(&s, TEMPO);
    assert!(tail > 20.0, "{tail}");
    let (x, back) = song(&s);
    let p = play(&s, true, &x, None);
    let quiet_blocks = (back - (0.5 * SR) as usize / BLOCK * BLOCK) / BLOCK;
    let hold_blocks = ((tail + 1.0) * SR as f64) as usize / BLOCK;
    // Idle only for what is left of the silence after the tail and the second after it (a block's rounding)
    assert!(p.idle > 0 && p.idle <= quiet_blocks - hold_blocks + 1, "idle {} of {quiet_blocks}", p.idle);
    assert!(diff(&p, &play(&s, false, &x, None)) <= SAME);
}

#[test]
fn the_longest_delay_rings_out_before_it_is_skipped() {
    // Time 4 beats at 60 BPM, Feedback all the way: echoes 4 s apart for minutes (a cap at two minutes cut them off
    // at −27 dB, review). Compared as it plays, block by block, with the chain run all through.
    let tempo = 60.0;
    let s = [FxSetting { kind: FxKind::Delay, on: true, knobs: [1.0, 1.0, 1.0, 0.0, 0.5] }];
    let quiet = fx_chain::quiet_secs(&s, tempo);
    assert!(quiet > 400.0, "{quiet}");
    let (mut a, mut b) = (FxChain::new(&s, SR, tempo), FxChain::new(&s, SR, tempo));
    b.skips = false;
    let note = sound(0.5);
    let blocks = ((quiet + 3.0) * SR as f64) as usize / BLOCK;
    let (mut worst, mut idle) = (0f32, 0);
    let (mut al, mut ar, mut bl, mut br) = ([0f32; BLOCK], [0f32; BLOCK], [0f32; BLOCK], [0f32; BLOCK]);
    for i in 0..blocks {
        for j in 0..BLOCK {
            let x = note.get(i * BLOCK + j).copied().unwrap_or(0.0);
            (al[j], ar[j], bl[j], br[j]) = (x, -x, x, -x);
        }
        a.process(&mut al, &mut ar, tempo);
        b.process(&mut bl, &mut br, tempo);
        idle += a.idle() as usize;
        for j in 0..BLOCK {
            worst = worst.max((al[j] - bl[j]).abs()).max((ar[j] - br[j]).abs());
        }
    }
    assert!(idle > 0, "never idle");
    assert!(worst <= SAME, "{worst} from the chain run all through");
}

#[test]
fn a_knob_turned_while_quiet_is_run_through() {
    let k = FxKind::Chorus.defaults();
    let s = [FxSetting { kind: FxKind::Chorus, on: true, knobs: k }];
    let (x, back) = song(&s);
    // Turned in the silence, after the chain has gone idle: it glides there, then goes idle again
    let at = back - (0.8 * SR) as usize / BLOCK * BLOCK;
    let mut k2 = k;
    k2[1] = 0.9;
    let t = [FxSetting { kind: FxKind::Chorus, on: true, knobs: k2 }];
    let (skipped, whole) = (play(&s, true, &x, Some((at, &t))), play(&s, false, &x, Some((at, &t))));
    assert!(diff(&skipped, &whole) <= SAME, "{}", diff(&skipped, &whole));
    // And switched off while quiet: settled once faded, skipped
    let off = [FxSetting { kind: FxKind::Chorus, on: false, knobs: k }];
    let p = play(&s, true, &x, Some((at, &off)));
    assert!(diff(&p, &play(&s, false, &x, Some((at, &off)))) <= SAME);
}

#[test]
fn an_lfo_comes_back_where_it_would_have_been() {
    // A slow, deep sweep: had the LFO stood still while skipped, the sound after the silence would be far off
    for kind in [FxKind::Chorus, FxKind::Flanger, FxKind::Phaser, FxKind::Filter] {
        let mut k = kind.defaults();
        match kind {
            FxKind::Filter => k[3] = 1.0,
            _ => k[0] = 1.0,
        }
        let s = [FxSetting { kind, on: true, knobs: k }];
        let (x, _) = song(&s);
        let (skipped, whole) = (play(&s, true, &x, None), play(&s, false, &x, None));
        assert!(skipped.idle > 0);
        assert!(diff(&skipped, &whole) <= SAME, "{kind:?}: {}", diff(&skipped, &whole));
    }
}

#[test]
fn skip_numbers() {
    for kind in ALL {
        let s = [FxSetting { kind, on: true, knobs: kind.defaults() }];
        let (x, _) = song(&s);
        let (a, b) = (play(&s, true, &x, None), play(&s, false, &x, None));
        println!("{:<11} idle {:>5} of {:>5} blocks, differs {:.2e}", kind.id(), a.idle, x.len() / BLOCK, diff(&a, &b));
    }
}
