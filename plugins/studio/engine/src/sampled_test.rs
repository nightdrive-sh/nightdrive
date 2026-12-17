// A sampled track's knobs (#5287), measured on what they render: at their defaults the instrument plays exactly as
// rustysynth alone does (an old song sounds the same), and turned they do what their names say. They need a SoundFont
// (Fedora's fluid-soundfont-gm): without one they say so and pass.
use crate::instrument::Instrument;
use crate::project::{Kind, Note, Project, SoundParams, Track};
use crate::render;
use crate::sampled::{Sampled, SoundBank};
use rustysynth::{Synthesizer, SynthesizerSettings};
use std::sync::Arc;

const SR: f32 = 48000.0;
/// Calliope Lead: a sustained, bright sound, so a filter and a fade both show
const PROGRAM: u8 = 82;
const KEY: u8 = 60;

fn bank() -> Option<Arc<SoundBank>> {
    let b = SoundBank::find().map(Arc::new);
    if b.is_none() {
        eprintln!("no SoundFont: the sampled knobs' tests are skipped");
    }
    b
}

/// The note held for `held` seconds, then `tail` more, from the instrument in blocks of 32 as the engine renders
fn play(inst: &mut dyn Instrument, held: f32, tail: f32) -> Vec<f32> {
    let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
    let mut out = Vec::new();
    let off = (held * SR) as usize / 32;
    let total = ((held + tail) * SR) as usize / 32;
    inst.note_on(KEY, 100);
    for b in 0..total {
        if b == off {
            inst.note_off(KEY);
        }
        inst.render(&mut l, &mut r);
        out.extend(l.iter().zip(r.iter()).map(|(a, b)| 0.5 * (a + b)));
    }
    out
}

fn sampled(bank: &SoundBank, p: &SoundParams) -> Sampled {
    let mut s = Sampled::new(bank, SR, PROGRAM, false);
    s.set_sound(p);
    s
}

/// Loudness in 10 ms windows
fn envelope(x: &[f32]) -> Vec<f32> {
    x.chunks(480).map(|c| (c.iter().map(|v| v * v).sum::<f32>() / c.len() as f32).sqrt()).collect()
}

/// The share of the sound's energy in its changes from sample to sample: higher for a brighter sound
fn brightness(x: &[f32]) -> f32 {
    let d: f32 = x.windows(2).map(|w| (w[1] - w[0]).powi(2)).sum();
    let e: f32 = x.iter().map(|v| v * v).sum();
    d / e.max(1e-12)
}

/// The first 10 ms window at half the loudest, and the last one above a thousandth of it
fn onset(env: &[f32]) -> usize {
    let peak = env.iter().cloned().fold(0.0, f32::max);
    env.iter().position(|&v| v >= 0.5 * peak).unwrap()
}
fn tail_end(env: &[f32]) -> usize {
    let peak = env.iter().cloned().fold(0.0, f32::max);
    env.iter().rposition(|&v| v > 0.001 * peak).unwrap()
}

#[test]
fn at_their_defaults_the_knobs_leave_the_instrument_as_rustysynth_plays_it() {
    let Some(bank) = bank() else { return };
    let mut ours = sampled(&bank, &SoundParams::default());
    let ours = play(&mut ours, 0.5, 1.0);
    // Today's instrument, as it was before the knobs: one Synthesizer, channel 1, its sound × the sampled gain
    let mut settings = SynthesizerSettings::new(SR as i32);
    settings.enable_reverb_and_chorus = false;
    settings.block_size = 64;
    let mut synth = Synthesizer::new(&bank.font, &settings).unwrap();
    synth.process_midi_message(0, 0xC0, PROGRAM as i32, 0);
    struct Plain(Synthesizer);
    impl Instrument for Plain {
        fn note_on(&mut self, key: u8, vel: u8) {
            self.0.note_on(0, key as i32, vel as i32)
        }
        fn note_off(&mut self, key: u8) {
            self.0.note_off(0, key as i32)
        }
        fn all_off(&mut self, hard: bool) {
            self.0.note_off_all(hard)
        }
        fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
            self.0.render(l, r);
            for x in l.iter_mut().chain(r.iter_mut()) {
                *x *= 3.0;
            }
        }
    }
    let plain = play(&mut Plain(synth), 0.5, 1.0);
    assert!(ours.iter().any(|v| v.abs() > 0.01), "the note sounds");
    assert_eq!(ours, plain, "the same to the sample");
}

#[test]
fn brightness_down_is_darker_and_resonance_rings_at_its_cutoff() {
    let Some(bank) = bank() else { return };
    // A piano: rich in overtones, where a Calliope Lead is nearly a sine in some SoundFonts (GeneralUser GS)
    let piano = |p: &SoundParams| {
        let mut s = Sampled::new(&bank, SR, 0, false);
        s.set_sound(p);
        play(&mut s, 0.6, 0.0)
    };
    let open = piano(&SoundParams::default());
    let dark = piano(&SoundParams { bright: 0.35, ..SoundParams::default() });
    let (bo, bd) = (brightness(&open[4800..]), brightness(&dark[4800..]));
    assert!(bd < bo * 0.75, "darker: {bd} against {bo}");
    let ringing = piano(&SoundParams { bright: 0.35, resonance: 0.9, ..SoundParams::default() });
    assert!(brightness(&ringing[4800..]) > bd, "the resonance lifts the cutoff's band");
}

#[test]
fn attack_up_swells_in_slower() {
    let Some(bank) = bank() else { return };
    let now = envelope(&play(&mut sampled(&bank, &SoundParams::default()), 1.5, 0.2));
    let slow = envelope(&play(&mut sampled(&bank, &SoundParams { attack: 0.6, ..SoundParams::default() }), 1.5, 0.2));
    let (a, b) = (onset(&now), onset(&slow));
    // Attack 0.6 is 3 s × 0.36 ≈ 1.1 s to full: half the loudness (a quarter of the gain) comes after ~0.27 s
    assert!(b >= a + 20, "half loud after {b}0 ms, against {a}0 ms");
}

#[test]
fn release_up_rings_on_longer_after_the_key_is_let_go() {
    let Some(bank) = bank() else { return };
    let now = envelope(&play(&mut sampled(&bank, &SoundParams::default()), 0.5, 3.0));
    let long = envelope(&play(&mut sampled(&bank, &SoundParams { release: 0.6, ..SoundParams::default() }), 0.5, 3.0));
    let (a, b) = (tail_end(&now), tail_end(&long));
    // Release 0.6 adds 5 s × 0.36 = 1.8 s to the instrument's own release
    assert!(b >= a + 50, "heard until {b}0 ms, against {a}0 ms");
}

#[test]
fn a_little_release_never_shortens_an_instrument_that_rings_long_by_itself() {
    let Some(bank) = bank() else { return };
    // Warm Pad: its own release is long, which a fade of Release's own length alone would cut
    let pad = |p: &SoundParams| {
        let mut s = Sampled::new(&bank, SR, 89, false);
        s.set_sound(p);
        envelope(&play(&mut s, 0.5, 6.0))
    };
    let now = tail_end(&pad(&SoundParams::default()));
    let little = tail_end(&pad(&SoundParams { release: 0.1, ..SoundParams::default() }));
    assert!(little + 5 >= now, "heard until {little}0 ms, against {now}0 ms");
}

#[test]
fn notes_with_their_own_envelopes_dont_move_each_other() {
    let Some(bank) = bank() else { return };
    // Two notes with Attack: the second, starting later, mustn't make the first swell again from nothing
    let mut s = sampled(&bank, &SoundParams { attack: 0.3, ..SoundParams::default() });
    let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
    s.note_on(KEY, 100);
    for _ in 0..1500 {
        s.render(&mut l, &mut r);
    }
    let mut alone = Vec::new();
    for _ in 0..15 {
        s.render(&mut l, &mut r);
        alone.extend_from_slice(&l);
    }
    s.note_on(KEY + 7, 100);
    let mut with = Vec::new();
    for _ in 0..15 {
        s.render(&mut l, &mut r);
        with.extend_from_slice(&l);
    }
    let (a, b) = (envelope(&alone)[0], envelope(&with)[0]);
    assert!(b > a * 0.8, "the first note sounds on at {b}, was {a}");
}

#[test]
fn drive_and_tune_change_the_sound_and_their_defaults_dont() {
    let Some(bank) = bank() else { return };
    let plain = play(&mut sampled(&bank, &SoundParams::default()), 0.5, 0.0);
    let driven = play(&mut sampled(&bank, &SoundParams { drive: 0.8, ..SoundParams::default() }), 0.5, 0.0);
    let peak = |x: &[f32]| x.iter().fold(0f32, |m, v| m.max(v.abs()));
    let rms = |x: &[f32]| (x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32).sqrt();
    // Saturated: fuller for its peaks
    assert!(rms(&driven) / peak(&driven) > 1.2 * rms(&plain) / peak(&plain));
    // A semitone up: about 6 % more zero crossings
    let sharp = play(&mut sampled(&bank, &SoundParams { tune: 1.0, ..SoundParams::default() }), 0.5, 0.0);
    let crossings = |x: &[f32]| x.windows(2).filter(|w| w[0] < 0.0 && w[1] >= 0.0).count() as f32;
    let ratio = crossings(&sharp[4800..]) / crossings(&plain[4800..]);
    assert!((1.03..1.09).contains(&ratio), "{ratio}");
}

fn song(sound: Option<&str>) -> Project {
    let sound = sound.map(|s| format!(r#", "sound": {s}"#)).unwrap_or_default();
    let json = format!(
        r#"{{ "tempo": 120, "bars": 1, "tracks": [ {{ "id": 1, "kind": "sampled", "program": {PROGRAM},
            "reverb": 0, "delay": 0{sound}, "notes": [ {{ "t": 0, "len": 1, "key": {KEY} }} ] }} ] }}"#
    );
    serde_json::from_str(&json).unwrap()
}

#[test]
fn an_old_song_renders_as_with_the_knobs_at_their_defaults_and_a_turned_one_differs() {
    let Some(bank) = bank() else { return };
    let old = song(None);
    assert_eq!(old.tracks[0].kind, Kind::Sampled);
    assert_eq!(old.tracks[0].sound, SoundParams::default());
    let neutral = song(Some(r#"{ "bright": 1, "resonance": 0, "attack": 0, "release": 0, "drive": 0, "tune": 0.5 }"#));
    let a = render::render(&old, Some(bank.clone()));
    assert_eq!(a, render::render(&neutral, Some(bank.clone())));
    // And the export hears the knobs as the window does
    // (on a piano, which has overtones to take away)
    let piano = |sound: Option<&str>| {
        let mut p = song(sound);
        p.tracks[0].program = 0;
        render::render(&p, Some(bank.clone()))
    };
    // The left side alone: a render's samples are interleaved, and the step from left to right isn't brightness
    let left = |x: Vec<f32>| x.into_iter().step_by(2).collect::<Vec<f32>>();
    let (open, dark) = (left(piano(None)), left(piano(Some(r#"{ "bright": 0.3 }"#))));
    assert!(brightness(&dark) < 0.75 * brightness(&open), "{} against {}", brightness(&dark), brightness(&open));
    // Saved with them, read back the same
    let mut t = Track { notes: vec![Note { t: 0.0, len: 1.0, key: KEY, vel: 100, fx: 0 }], ..Track::default() };
    t.sound.release = 0.4;
    let back: Track = serde_json::from_str(&serde_json::to_string(&t).unwrap()).unwrap();
    assert_eq!(back.sound, t.sound);
}

#[test]
fn a_stop_lets_notes_fade_by_release_as_a_key_let_go_does() {
    let Some(bank) = bank() else { return };
    let p = SoundParams { release: 0.8, ..SoundParams::default() };
    let tail = |stop: bool| {
        let mut s = sampled(&bank, &p);
        let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
        s.note_on(KEY, 100);
        for _ in 0..750 {
            s.render(&mut l, &mut r);
        }
        // The engine's stop: the song's notes let go, then the instrument told to let everything fade
        s.note_off(KEY);
        if stop {
            s.all_off(false);
        }
        let mut out = Vec::new();
        for _ in 0..1500 {
            s.render(&mut l, &mut r);
            out.extend_from_slice(&l);
        }
        envelope(&out[24000..48000])[0]
    };
    let (let_go, stopped) = (tail(false), tail(true));
    assert!(stopped > 0.8 * let_go, "after a stop {stopped}, after a key let go {let_go}");
}

#[test]
fn a_fifteenth_note_never_cuts_one_still_held() {
    let Some(bank) = bank() else { return };
    let p = SoundParams { attack: 0.02, release: 0.3, ..SoundParams::default() };
    // A held bass note, alone or with a run over it of more notes than there are channels (each let go as the next
    // comes): under the run it sounds as alone, the last 10 ms before it would be let go
    let level = |with_run: bool| {
        let mut s = sampled(&bank, &p);
        let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
        let mut last = Vec::new();
        s.note_on(40, 100);
        for b in 0..(300 + 16 * 30 + 6000) {
            if with_run && b >= 300 && (b - 300) % 30 == 0 && b < 300 + 16 * 30 {
                let key = 60 + ((b - 300) / 30) as u8;
                if key > 60 {
                    s.note_off(key - 1);
                }
                s.note_on(key, 100);
            }
            if with_run && b == 300 + 16 * 30 {
                s.note_off(75);
            }
            s.render(&mut l, &mut r);
            if b >= 300 + 16 * 30 + 6000 - 15 {
                last.extend_from_slice(&l);
            }
        }
        (envelope(&last)[0], s.idle_slots())
    };
    let ((alone, _), (under, free)) = (level(false), level(true));
    assert!((under - alone).abs() < 0.05 * alone, "the held note at {under}, alone {alone}");
    // And once the run's tails are over, new notes get channels (and their Attack) again
    assert!(free >= 13, "{free} channels free");
}

#[test]
fn an_export_holds_a_long_release_to_its_end() {
    let Some(bank) = bank() else { return };
    let short = render::render(&song(None), Some(bank.clone()));
    let long = render::render(&song(Some(r#"{ "release": 1 }"#)), Some(bank));
    // Release 1 adds 5 s to the tail, and the file ends in silence
    assert!(long.len() >= short.len() + 2 * 48000 * 5 - 2 * 4800);
    let end = &long[long.len() - 4800..];
    assert!(end.iter().all(|v| v.abs() < 1e-3), "the file ends while the note is still heard");
}
