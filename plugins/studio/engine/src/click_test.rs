// The metronome (#5300): the live engine's output with it on at a known tempo has a click on each beat, the bar's first
// louder; with it off, and in an export, there is none.
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::Project;
use std::sync::Arc;

const SR: f32 = 48000.0;
/// Blocks of an odd size, as a sound card may ask, so beats fall inside them and not on their edges
const BLOCK: usize = 250;

fn song(tempo: f64, loop_end: f64) -> Project {
    serde_json::from_value(serde_json::json!({
        "tempo": tempo, "bars": 2, "beatsPerBar": 4, "loopStart": 0, "loopEnd": loop_end
    }))
    .unwrap()
}

/// The live engine's left channel for `secs`, played from the song's start, with the metronome as given
fn live(p: &Project, metronome: Option<f32>, secs: f32) -> Vec<f32> {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SR, None);
    control.set_project(p);
    if let Some(volume) = metronome {
        control.send(Cmd::Metronome { on: true, volume });
    }
    control.send(Cmd::Play(0.0));
    let frames = (secs * SR) as usize;
    let mut out = Vec::with_capacity(frames);
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    while out.len() < frames {
        engine.render(&mut l, &mut r);
        out.extend_from_slice(&l);
    }
    out.truncate(frames);
    out
}

/// Where each click starts (the first sample over a threshold after 10 ms of quiet) and its loudest sample
fn clicks(s: &[f32]) -> Vec<(usize, f32)> {
    let quiet = (0.01 * SR) as usize;
    let mut out: Vec<(usize, f32)> = Vec::new();
    let mut last_loud: Option<usize> = None;
    for (i, v) in s.iter().map(|v| v.abs()).enumerate() {
        if v < 0.01 {
            continue;
        }
        match last_loud {
            Some(j) if i - j < quiet => {
                let c = out.last_mut().unwrap();
                c.1 = c.1.max(v);
            }
            _ => out.push((i, v)),
        }
        last_loud = Some(i);
    }
    out
}

#[test]
fn clicks_on_the_beats_the_bars_first_accented() {
    // 120 BPM: a beat every half second, 24 000 samples
    let out = live(&song(120.0, 0.0), Some(1.0), 2.2);
    let found = clicks(&out);
    let at: Vec<usize> = found.iter().map(|c| c.0).collect();
    assert_eq!(at.len(), 5, "{found:?}");
    for (i, a) in at.iter().enumerate() {
        // The fade in reaches the threshold within a few samples of the beat
        let beat = i * 24000;
        assert!(*a >= beat && *a < beat + 48, "click {i} at {a}, the beat at {beat}");
    }
    // Beat 1 and beat 5 (the next bar's first) are accented, 2–4 not
    let peak: Vec<f32> = found.iter().map(|c| c.1).collect();
    for i in [1, 2, 3] {
        assert!(peak[0] > peak[i] * 1.3 && peak[4] > peak[i] * 1.3, "{peak:?}");
    }
}

#[test]
fn round_a_loop_the_click_comes_on_its_start() {
    // A loop of two beats at 120: beats 0, 1, then 0 again (accented, a bar's first) and 1
    let found = clicks(&live(&song(120.0, 2.0), Some(1.0), 1.8));
    let at: Vec<usize> = found.iter().map(|c| c.0).collect();
    assert_eq!(at.len(), 4, "{found:?}");
    assert!(at[2] >= 48000 && at[2] < 48048, "{at:?}");
    assert!(found[2].1 > found[1].1 * 1.3, "the loop's start is the bar's first beat: {found:?}");
}

#[test]
fn no_click_when_off_or_in_an_export() {
    let p = song(120.0, 0.0);
    assert!(live(&p, None, 1.2).iter().all(|v| *v == 0.0), "off: silence");
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let control = Control::new(ce, SR, None);
    // Turned on, then off again: none either
    control.send(Cmd::Metronome { on: true, volume: 1.0 });
    control.send(Cmd::Metronome { on: false, volume: 1.0 });
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    for _ in 0..200 {
        engine.render(&mut l, &mut r);
        assert!(l.iter().all(|v| *v == 0.0));
    }
    // An export of a song without notes is silence: the render never turns the metronome on
    assert!(crate::render::render(&p, None).iter().all(|v| *v == 0.0));
}

#[test]
fn stopped_it_doesnt_click() {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SR, ee, Arc::new(Shared::default()));
    let control = Control::new(ce, SR, None);
    control.send(Cmd::Metronome { on: true, volume: 1.0 });
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    for _ in 0..400 {
        engine.render(&mut l, &mut r);
        assert!(l.iter().all(|v| *v == 0.0));
    }
}
