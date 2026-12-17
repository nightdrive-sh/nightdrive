// The Volume knob turned while the song plays (#5315: around 30 % it cut out or crackled). Through the window's own path
// (the track as JSON, Control::set_track, the audio thread), the level follows the knob up and down with no hole, and
// a level changed at once, however far, never steps from one sample to the next. `cargo test volume -- --nocapture`
// prints the sweep's numbers.
use crate::control::{mix_of, Control};
use crate::engine::{self, Cmd, Engine, Shared};
use crate::instrument::Instrument;
use crate::mix_glide::{volume_gain, MixGlide, GLIDE_SECS};
use crate::project::{Kind, Note, Project, Track};
use crate::sampled::SoundBank;
use std::sync::Arc;

const SR: f32 = 48000.0;
const BLOCK: usize = 256;
/// The Volume knob's range in the window (MixStrip.qml): 0–1 on the knob is 0–1.2
const VOLUME_MAX: f32 = 1.2;
/// The knob's drag: 160 px end to end, so a pixel is a step
const DRAG_STEPS: f32 = 160.0;
/// A pointer moving sends a change about every 16 ms: three blocks
const EVERY: usize = 3;

/// A note held across the whole song, again and again, dry (no reverb or delay, which would blur the level)
fn song(kind: Kind) -> Project {
    let notes = (0..16).map(|i| Note { t: i as f64 * 2.0, len: 2.0, key: 60, vel: 100, fx: 0 }).collect();
    let t = Track { id: 1, kind, program: 0, reverb: 0.0, delay: 0.0, notes, ..Track::default() };
    Project { bars: 8, tracks: vec![t], ..Project::default() }
}

fn engine(bank: bool) -> (Engine, Control) {
    let (ce, ee) = engine::link();
    let bank = if bank { SoundBank::find().map(Arc::new) } else { None };
    (Engine::new(SR, ee, Arc::new(Shared::default())), Control::new(ce, SR, bank))
}

/// The song's left channel with `volume(block)` sent before a block, as the window sends it: the track as JSON
fn render(kind: Kind, volume: &dyn Fn(usize) -> Option<f32>, blocks: usize) -> Vec<f32> {
    let (mut engine, mut control) = engine(true);
    let mut p = song(kind);
    // The song opened where the sweep starts, so it doesn't glide there from the default
    p.tracks[0].volume = volume(0).unwrap_or(p.tracks[0].volume);
    control.set_project(&p);
    control.send(Cmd::Play(0.0));
    let mut json = serde_json::to_value(&p.tracks[0]).unwrap();
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    let mut out = Vec::with_capacity(blocks * BLOCK);
    for b in 0..blocks {
        if let Some(v) = volume(b) {
            json["volume"] = serde_json::json!(v);
            control.set_track(&serde_json::from_value(json.clone()).unwrap(), false);
        }
        engine.render(&mut l, &mut r);
        out.extend_from_slice(&l);
    }
    out
}

/// The knob 0 → 1 → 0 over `blocks`, a pixel a step
fn knob(b: usize, blocks: usize) -> f32 {
    let x = b as f32 / blocks as f32 * 2.0;
    ((if x > 1.0 { 2.0 - x } else { x }) * DRAG_STEPS).round() / DRAG_STEPS
}

fn rms(x: &[f32]) -> f32 {
    (x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32).sqrt()
}

#[test]
fn volume_swept_while_playing_follows_the_knob_with_no_hole() {
    let blocks = SR as usize * 6 / BLOCK;
    // 20 ms windows, each compared with the same 20 ms played at Volume 1: their ratio is the gain the knob gave
    let win = BLOCK * 4;
    for kind in [Kind::Synth, Kind::Fm, Kind::Sampled] {
        let dry = render(kind.clone(), &|b| (b == 0).then_some(1.0), blocks);
        let wet = render(kind.clone(), &|b| (b % EVERY == 0).then(|| knob(b, blocks) * VOLUME_MAX), blocks);
        println!("{kind:?}: knob → level (dB under Volume 1; expected)");
        let mut last: Option<f32> = None;
        for w in 1..blocks * BLOCK / win {
            let (s, e) = (w * win, (w + 1) * win);
            let d = rms(&dry[s..e]);
            if d < 1e-3 {
                continue; // between notes
            }
            let k = knob(s / BLOCK, blocks);
            let got = rms(&wet[s..e]) / d;
            // What the knob asked for over the window, as last sent before each block (it moves within the window)
            let sent = |b: usize| volume_gain(knob(b - b % EVERY, blocks) * VOLUME_MAX);
            let want = ((s / BLOCK..e / BLOCK).map(|b| sent(b).powi(2)).sum::<f32>() / (win / BLOCK) as f32).sqrt();
            if w % 12 == 0 {
                let db = |g: f32| 20.0 * g.max(1e-6).log10();
                println!("  {:>3.0} %  {:>6.1} dB  ({:>6.1})", k * 100.0, db(got), db(want));
            }
            // Within 15 % of the gain the knob says (the knob moved within the window, and the glide lags it a little)
            if k > 0.05 {
                assert!(got > 0.0, "{kind:?}: silent with the knob at {:.0} %", k * 100.0);
                assert!(
                    (got / want - 1.0).abs() < 0.15,
                    "{kind:?}: knob {:.0} %: gain {got:.4}, not {want:.4}",
                    k * 100.0
                );
            }
            // Up as the knob goes up, down as it comes back
            if let Some(prev) = last {
                let rising = s < blocks * BLOCK / 2;
                let ok = if rising { got >= prev * 0.97 } else { got <= prev * 1.03 };
                assert!(ok, "{kind:?}: knob {:.0} %: the level went the wrong way ({prev:.4} → {got:.4})", k * 100.0);
            }
            last = Some(got);
        }
    }
}

/// A steady level in, so the output is the gain itself, sample by sample
struct Steady;
impl Instrument for Steady {
    fn note_on(&mut self, _key: u8, _vel: u8) {}
    fn note_off(&mut self, _key: u8) {}
    fn all_off(&mut self, _hard: bool) {}
    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        l.fill(0.25);
        r.fill(0.25);
    }
}

#[test]
fn a_volume_or_pan_changed_at_once_glides_instead_of_clicking() {
    let (mut engine, mut control) = engine(false);
    let mut t = Track { id: 1, reverb: 0.0, delay: 0.0, volume: 0.0, ..Track::default() };
    control.set_project(&Project { tracks: vec![t.clone()], ..Project::default() });
    control.send(Cmd::Track(Box::new(mix_of(&t)), Some(Box::new(Steady))));
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    engine.render(&mut l, &mut r);
    // From silence to the top in one change (a click on the arc's end), back to the default (a double click), and Pan
    // from one side to the other
    let changes: [(f32, f32); 3] = [(VOLUME_MAX, 0.0), (0.8, 0.0), (0.8, 1.0)];
    let coef = MixGlide::coef(SR);
    let mut prev = l[BLOCK - 1];
    for (volume, pan) in changes {
        t.volume = volume;
        t.pan = pan;
        control.set_track(&t, false);
        let mut worst = 0f32;
        // ~80 ms: the glide is there long before
        for _ in 0..15 {
            engine.render(&mut l, &mut r);
            for (&a, &b) in l.iter().zip(r.iter()) {
                worst = worst.max((a - prev).abs());
                prev = a;
                assert!(b.is_finite());
            }
        }
        // The whole way, 0.25 × 1.44 here, in steps no bigger than its glide's first: a gain that stepped there
        // at once moved 0.36 in one sample
        assert!(worst <= 0.36 * coef * 1.01, "volume {volume}, pan {pan}: a step of {worst} in one sample");
        let want = 0.25 * volume_gain(volume) * std::f32::consts::SQRT_2 * crate::dsp::pan_gains(pan).0;
        assert!((l[BLOCK - 1] - want).abs() < 1e-4, "volume {volume}: settled at {}, not {want}", l[BLOCK - 1]);
    }
    // There within a few glide times, not lagging the hand: 99 % after 4.6 of them
    const { assert!(GLIDE_SECS * 4.6 < 0.03) };
}

#[test]
fn a_glide_settles_on_its_target_and_stays_there() {
    let coef = MixGlide::coef(SR);
    let mix = |volume: f32, pan: f32| mix_of(&Track { volume, pan, reverb: 0.3, delay: 0.1, ..Track::default() });
    // Up and down between levels near 1, where f32's steps are coarsest, and to silence
    for (from, to) in [(0.0, 0.8), (0.8, 1.0), (0.0, VOLUME_MAX), (0.3, 0.5), (0.8, 0.2), (0.5, 0.0)] {
        let mut g = MixGlide::at(&mix(from, -0.4));
        let target = crate::mix_glide::targets(&mix(to, 0.4));
        // 0.1 s is twenty glide times: settled, so the engine's block takes the quick way again
        for _ in 0..(SR as usize / 10) {
            g.step(&target, coef);
        }
        assert!(g.settled(&target), "{from} → {to}: at {:?}, not {target:?}", g.now);
    }
}
