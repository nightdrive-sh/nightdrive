// Recording's count-in (#5378): the live engine clicks the bars before the start whether the metronome is on or not,
// from negative beats at the song's start, then stops clicking (metronome off) as recording begins exactly on the
// start; the clock says the stretch a take may start in begins when the start is heard, so nothing captured during the
// count is recorded (capture.rs).
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::Project;
use std::sync::atomic::Ordering;
use std::sync::Arc;

const SR: f32 = 48000.0;
const BLOCK: usize = 250;

fn song() -> Project {
    serde_json::from_value(serde_json::json!({"tempo": 120.0, "bars": 4, "beatsPerBar": 4})).unwrap()
}

/// The live engine and its shared state, the song sent, the metronome as given
fn engine(metronome: bool) -> (Engine, Control, Arc<Shared>) {
    let (ce, ee) = engine::link();
    let shared = Arc::new(Shared::default());
    let engine = Engine::new(SR, ee, shared.clone());
    let mut control = Control::new(ce, SR, None);
    control.set_project(&song());
    control.send(Cmd::Metronome { on: metronome, volume: 1.0 });
    (engine, control, shared)
}

/// Where each click starts: the first sample over a threshold after 10 ms of quiet
fn clicks(s: &[f32]) -> Vec<usize> {
    let quiet = (0.01 * SR) as usize;
    let mut out = Vec::new();
    let mut last: Option<usize> = None;
    for (i, v) in s.iter().enumerate() {
        if v.abs() < 0.01 {
            continue;
        }
        if last.is_none_or(|j| i - j >= quiet) {
            out.push(i);
        }
        last = Some(i);
    }
    out
}

/// `secs` of the left channel, each block said heard at its first sample's time (from 0 ns)
fn run(e: &mut Engine, secs: f32, from_frame: usize) -> Vec<f32> {
    let frames = (secs * SR) as usize;
    let mut out = Vec::with_capacity(frames);
    let (mut l, mut r) = (vec![0f32; BLOCK], vec![0f32; BLOCK]);
    while out.len() < frames {
        let ns = ((from_frame + out.len()) as f64 * 1e9 / SR as f64) as u64;
        e.render_at(&mut l, &mut r, Some(ns));
        out.extend_from_slice(&l);
    }
    out
}

#[test]
fn a_bar_counted_in_at_the_songs_start_with_the_metronome_off() {
    let (mut e, control, shared) = engine(false);
    // One bar of 4 at 120 BPM before beat 0: clicks at 0, 0.5, 1 and 1.5 s, then none, the metronome being off
    control.send(Cmd::CountIn { from: -4.0, to: 0.0 });
    let out = run(&mut e, 1.9, 0);
    assert!(shared.counting.load(Ordering::Relaxed), "still counting at 1.9 s");
    let beat = f64::from_bits(shared.beat.load(Ordering::Relaxed));
    assert!((-0.3..-0.1).contains(&beat), "beat {beat}");
    // The take's stretch begins when beat 0 is heard: 2 s in
    let c = shared.clock.read().unwrap();
    assert!((c.from_ns as f64 - 2e9).abs() < 1e5, "from {} ns", c.from_ns);
    let at = clicks(&out);
    assert_eq!(at.len(), 4, "{at:?}");
    for (i, a) in at.iter().enumerate() {
        assert!(*a >= i * 24000 && *a < i * 24000 + 48, "click {i} at {a}");
    }
    let later = run(&mut e, 2.0, out.len());
    assert!(!shared.counting.load(Ordering::Relaxed));
    assert!(clicks(&later).is_empty(), "the count is over and the metronome off");
    // The stretch stays where the count ended, as the song plays on
    let c = shared.clock.read().unwrap();
    assert!((c.from_ns as f64 - 2e9).abs() < 1e5, "from {} ns", c.from_ns);
    assert!(c.beat > 3.0, "beat {}", c.beat);
}

#[test]
fn two_bars_before_a_later_start_with_the_metronome_on_click_on() {
    let (mut e, control, shared) = engine(true);
    // From beat 8 (bar 3) with two bars: the song plays from beat 0, eight clicks, then the metronome's go on
    control.send(Cmd::CountIn { from: 0.0, to: 8.0 });
    let out = run(&mut e, 5.4, 0);
    assert!(!shared.counting.load(Ordering::Relaxed));
    let c = shared.clock.read().unwrap();
    assert!((c.from_ns as f64 - 4e9).abs() < 1e5, "from {} ns", c.from_ns);
    assert_eq!(clicks(&out).len(), 11, "{:?}", clicks(&out));
}

#[test]
fn stop_ends_the_count() {
    let (mut e, control, shared) = engine(false);
    control.send(Cmd::CountIn { from: -4.0, to: 0.0 });
    run(&mut e, 0.7, 0);
    control.send(Cmd::Stop);
    let out = run(&mut e, 2.0, 0);
    assert!(!shared.counting.load(Ordering::Relaxed) && !shared.playing.load(Ordering::Relaxed));
    assert!(clicks(&out).is_empty());
    // And Play afterwards starts at once, at its beat, counting nothing
    control.send(Cmd::Play(0.0));
    run(&mut e, 0.1, 0);
    assert!(!shared.counting.load(Ordering::Relaxed));
    assert!(f64::from_bits(shared.beat.load(Ordering::Relaxed)) > 0.0);
}

#[test]
fn a_locate_in_the_count_starts_the_take_there() {
    let (mut e, control, shared) = engine(false);
    control.send(Cmd::CountIn { from: 4.0, to: 8.0 });
    let first = run(&mut e, 0.5, 0);
    // A second beat of the count: the marker moved, the song plays on from there, recording at once
    control.send(Cmd::Locate(2.0));
    run(&mut e, 0.1, first.len());
    assert!(!shared.counting.load(Ordering::Relaxed));
    let c = shared.clock.read().unwrap();
    assert!((c.from_ns as f64 - 0.5e9).abs() < 0.01e9, "from {} ns, not the count's end at 2 s", c.from_ns);
}

#[test]
fn a_start_past_where_the_song_plays_round_counts_to_its_start() {
    let (mut e, control, shared) = engine(false);
    // A 16-beat song without a loop: beat 20 is never reached, so the bar's count leads to beat 0
    control.send(Cmd::CountIn { from: 16.0, to: 20.0 });
    run(&mut e, 2.2, 0);
    assert!(!shared.counting.load(Ordering::Relaxed), "the count ended");
    let beat = f64::from_bits(shared.beat.load(Ordering::Relaxed));
    assert!((0.0..1.0).contains(&beat), "beat {beat}");
}
