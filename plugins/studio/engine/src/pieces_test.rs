// A drum track's pieces (#5431), measured on what they render: at 0 dB and centred a kit plays as it did before them,
// to the bit (the drum machines and the SoundFont's kits alike), a piece panned or turned down moves only its own
// sound, a hat on a channel of its own still chokes the open one, and an export hears them as the window does. The
// SoundFont's need one (Fedora's fluid-soundfont-gm): without it they say so and pass.
use crate::drums::DrumMachine;
use crate::instrument::Instrument;
use crate::pieces::{db_gain, Pieces};
use crate::project::{Piece, Project};
use crate::render;
use crate::sampled::{Sampled, SoundBank};
use rustysynth::{Synthesizer, SynthesizerSettings};
use std::sync::Arc;

const SR: f32 = 48000.0;
const KICK: u8 = 36;
const SNARE: u8 = 38;
const CLOSED_HAT: u8 = 42;
const OPEN_HAT: u8 = 46;

fn bank() -> Option<Arc<SoundBank>> {
    let b = SoundBank::find().map(Arc::new);
    if b.is_none() {
        eprintln!("no SoundFont: the sampled kit's pieces' tests are skipped");
    }
    b
}

/// The keys struck at once, then `secs` of sound in blocks of 32 as the engine renders: (left, right)
fn play(inst: &mut dyn Instrument, keys: &[u8], secs: f32) -> (Vec<f32>, Vec<f32>) {
    let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
    let (mut outl, mut outr) = (Vec::new(), Vec::new());
    for &k in keys {
        inst.note_on(k, 100);
    }
    for _ in 0..(secs * SR) as usize / 32 {
        inst.render(&mut l, &mut r);
        outl.extend_from_slice(&l);
        outr.extend_from_slice(&r);
    }
    (outl, outr)
}

fn energy(x: &[f32]) -> f32 {
    x.iter().map(|v| v * v).sum()
}

fn with(key: u8, db: f32, pan: f32) -> Pieces {
    let mut p = Pieces::default();
    p.gain[key as usize] = db_gain(db);
    p.pan[key as usize] = pan;
    p
}

#[test]
fn a_drum_machine_at_its_defaults_plays_as_before_and_a_panned_snare_moves_alone() {
    for kit in ["808", "909", "lofi"] {
        let before = play(&mut DrumMachine::new(kit, SR), &[KICK, SNARE], 0.5);
        let mut flat = DrumMachine::new(kit, SR);
        flat.set_pieces(&Pieces::default());
        assert_eq!(play(&mut flat, &[KICK, SNARE], 0.5), before, "{kit}: the same to the sample");
        assert!(energy(&before.0) > 1.0, "{kit} sounds");

        // The snare hard right: nothing of it on the left, louder on the right than in the middle
        let mut right = DrumMachine::new(kit, SR);
        right.set_pieces(&with(SNARE, 0.0, 1.0));
        let (l, r) = play(&mut right, &[SNARE], 0.5);
        let (ml, _) = play(&mut DrumMachine::new(kit, SR), &[SNARE], 0.5);
        assert!(energy(&l) < 1e-6 * energy(&r), "{kit}: left {} right {}", energy(&l), energy(&r));
        assert!(energy(&r) > 1.5 * energy(&ml), "{kit}: as loud in all as in the middle");
        // The kick struck with it stays where it was
        let kick = play(&mut DrumMachine::new(kit, SR), &[KICK], 0.5);
        let mut both = DrumMachine::new(kit, SR);
        both.set_pieces(&with(SNARE, 0.0, 1.0));
        let (bl, _) = play(&mut both, &[KICK, SNARE], 0.5);
        // (as near as can be told: the voices share one noise, so the kick's click differs a little)
        let ratio = energy(&bl) / energy(&kick.0);
        assert!((0.97..1.03).contains(&ratio), "{kit}: the left is the kick alone, {ratio}");

        // −6 dB is half the level
        let mut down = DrumMachine::new(kit, SR);
        down.set_pieces(&with(KICK, -6.0, 0.0));
        let (dl, _) = play(&mut down, &[KICK], 0.5);
        let ratio = (energy(&dl) / energy(&kick.0)).sqrt();
        let want = if kit == "lofi" { 0.4..0.6 } else { 0.49..0.51 };
        assert!(want.contains(&ratio), "{kit}: −6 dB gave {ratio}");
    }
}

#[test]
fn a_piece_turned_while_it_rings_glides_rather_than_steps() {
    let (mut m, mut plain) = (DrumMachine::new("808", SR), DrumMachine::new("808", SR));
    m.note_on(49, 110);
    plain.note_on(49, 110);
    let (mut l, mut r, mut pl) = ([0f32; 32], [0f32; 32], [0f32; 32]);
    for _ in 0..40 {
        m.render(&mut l, &mut r);
        plain.render(&mut pl, &mut r);
    }
    // Hard right at once: the left side fades out over the block, a 32nd of the way each sample
    m.set_pieces(&with(49, 0.0, 1.0));
    m.render(&mut l, &mut r);
    plain.render(&mut pl, &mut r);
    for i in [0, 15, 31] {
        let want = pl[i] * (31 - i) as f32 / 32.0;
        assert!((l[i] - want).abs() < 1e-5, "sample {i}: {} for {want}", l[i]);
    }
    m.render(&mut l, &mut r);
    assert!(l.iter().all(|v| v.abs() < 1e-6), "then gone from the left");
}

fn kit(bank: &SoundBank, p: Option<&Pieces>) -> Sampled {
    let mut s = Sampled::new(bank, SR, 0, true);
    if let Some(p) = p {
        s.set_pieces(p);
    }
    s
}

#[test]
fn a_soundfont_kit_at_its_defaults_plays_as_rustysynth_does() {
    let Some(bank) = bank() else { return };
    // The kit as it played before the pieces: channel 10 at the player's own level, its sound × the sampled gain
    let mut settings = SynthesizerSettings::new(SR as i32);
    settings.enable_reverb_and_chorus = false;
    settings.block_size = 64;
    let synth = Synthesizer::new(&bank.font, &settings).unwrap();
    struct Plain(Synthesizer);
    impl Instrument for Plain {
        fn note_on(&mut self, key: u8, vel: u8) {
            self.0.note_on(9, key as i32, vel as i32)
        }
        fn note_off(&mut self, key: u8) {
            self.0.note_off(9, key as i32)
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
    let keys = [KICK, SNARE, CLOSED_HAT, 49];
    let plain = play(&mut Plain(synth), &keys, 1.0);
    assert!(energy(&plain.0) > 1.0, "the kit sounds");
    assert_eq!(play(&mut kit(&bank, None), &keys, 1.0), plain, "the same to the sample");
    assert_eq!(play(&mut kit(&bank, Some(&Pieces::default())), &keys, 1.0), plain, "set flat, still the same");
}

#[test]
fn a_soundfont_kits_piece_pans_and_turns_on_its_own() {
    let Some(bank) = bank() else { return };
    let (ml, mr) = play(&mut kit(&bank, None), &[SNARE], 0.6);
    let (l, r) = play(&mut kit(&bank, Some(&with(SNARE, 0.0, 1.0))), &[SNARE], 0.6);
    assert!(energy(&l) < 0.05 * energy(&r), "panned right: left {} right {}", energy(&l), energy(&r));
    assert!(energy(&r) > energy(&mr), "louder on the right than it was");
    assert!(energy(&ml) > 0.0);
    // +4 dB, the top, and −6 dB
    for (db, want) in [(4.0, 1.58), (-6.0, 0.5)] {
        let (ul, _) = play(&mut kit(&bank, Some(&with(SNARE, db, 0.0))), &[SNARE], 0.6);
        let ratio = (energy(&ul) / energy(&ml)).sqrt();
        assert!((ratio / want - 1.0).abs() < 0.03, "{db} dB gave {ratio}");
    }
    // The kick played with it is as it was
    let kick = play(&mut kit(&bank, None), &[KICK], 0.6);
    let mut k = kit(&bank, Some(&with(SNARE, -30.0, 1.0)));
    assert_eq!(play(&mut k, &[KICK], 0.6), kick, "the kick untouched");
}

#[test]
fn a_closed_hat_on_a_channel_of_its_own_still_chokes_the_open_one() {
    let Some(bank) = bank() else { return };
    let ring = |p: Option<&Pieces>| {
        let mut s = kit(&bank, p);
        s.note_on(OPEN_HAT, 110);
        let (mut l, mut r) = ([0f32; 32], [0f32; 32]);
        for _ in 0..300 {
            s.render(&mut l, &mut r);
        }
        s.note_on(CLOSED_HAT, 1);
        // The closed hat struck softly, so what rings after a moment is the open one
        let (l, _) = play(&mut s, &[], 0.6);
        energy(&l[(0.3 * SR) as usize..])
    };
    let choked = ring(None);
    let open_alone = {
        let mut s = kit(&bank, None);
        let (l, _) = play(&mut s, &[OPEN_HAT], 0.8 + 300.0 * 32.0 / SR);
        energy(&l[(300 * 32 + (0.3 * SR) as usize)..])
    };
    if open_alone < 1e-4 {
        eprintln!("this SoundFont's open hat doesn't ring past half a second: the choke isn't heard");
        return;
    }
    assert!(choked < 0.5 * open_alone, "the kit's own choke");
    for p in [with(CLOSED_HAT, 0.0, -0.5), with(OPEN_HAT, 0.0, 0.5)] {
        let c = ring(Some(&p));
        assert!(c < 0.5 * open_alone, "choked across channels: {c} against {open_alone}");
    }
}

fn drum_song(kit: &str, pieces: &str) -> Project {
    let json = format!(
        r#"{{ "tempo": 120, "bars": 1, "tracks": [ {{ "id": 1, "kind": "drums", "kit": "{kit}", "pieces": {pieces},
            "notes": [ {{ "t": 0, "len": 0.25, "key": {SNARE} }} ] }} ] }}"#
    );
    serde_json::from_str(&json).unwrap()
}

#[test]
fn an_export_hears_a_panned_snare_on_the_right() {
    let sides = |x: &[f32]| {
        let l: Vec<f32> = x.iter().step_by(2).copied().collect();
        let r: Vec<f32> = x.iter().skip(1).step_by(2).copied().collect();
        (energy(&l), energy(&r))
    };
    let mut kits = vec!["808"];
    let b = bank();
    if b.is_some() {
        kits.push("gm:0");
    }
    for k in kits {
        let (l, r) = sides(&render::render(&drum_song(k, "[]"), b.clone()));
        assert!((l - r).abs() < 0.01 * l, "{k}: centred");
        let (l, r) = sides(&render::render(&drum_song(k, r#"[{ "key": 38, "pan": 1 }]"#), b.clone()));
        assert!(l < 0.05 * r, "{k}: left {l} right {r}");
    }
    // Read and written back as the window has them; a piece left out is at 0
    let p = drum_song("808", r#"[{ "key": 38, "gain": -3.5, "pan": 0.25 }, { "key": 42, "pan": -1 }]"#);
    let t = &p.tracks[0];
    assert_eq!(t.pieces[0], Piece { key: 38, gain: -3.5, pan: 0.25, extra: Default::default() });
    assert_eq!((t.pieces[1].gain, t.pieces[1].pan), (0.0, -1.0));
    let back: Project = serde_json::from_str(&serde_json::to_string(&p).unwrap()).unwrap();
    assert_eq!(back.tracks[0].pieces, t.pieces);
    // A song without them is written without the key
    let plain = serde_json::to_string(&drum_song("808", "[]")).unwrap();
    assert!(!plain.contains("pieces"), "{plain}");
}

/// A playing song's snare panned through the window's own path (the track as JSON without its notes, as a knob's step
/// sends it, Control::set_track, the audio thread): the next snare is on the right, and back in the middle once set back
#[test]
fn a_piece_turned_while_the_song_plays_is_heard_at_once() {
    use crate::control::Control;
    use crate::engine::{self, Cmd, Engine, Shared};
    let mut kits = vec!["909"];
    let b = bank();
    if b.is_some() {
        kits.push("gm:0");
    }
    for k in kits {
        let (ce, ee) = engine::link();
        let (mut engine, mut control) =
            (Engine::new(SR, ee, Arc::new(Shared::default())), Control::new(ce, SR, b.clone()));
        let mut p = drum_song(k, "[]");
        // A snare on every beat
        p.tracks[0].notes =
            (0..4).map(|i| crate::project::Note { t: i as f64, len: 0.25, key: SNARE, vel: 100, fx: 0 }).collect();
        control.set_project(&p);
        control.send(Cmd::Play(0.0));
        let mut json = serde_json::to_value(&p.tracks[0]).unwrap();
        json.as_object_mut().unwrap().remove("notes");
        // Half a second a beat at 120: one beat in the middle, the next with the snare right, then back
        let mut beat = |pieces: serde_json::Value| {
            json["pieces"] = pieces;
            control.set_track(&serde_json::from_value(json.clone()).unwrap(), true);
            let (mut l, mut r) = (vec![0f32; 256], vec![0f32; 256]);
            let (mut el, mut er) = (0.0, 0.0);
            for _ in 0..(0.5 * SR) as usize / 256 {
                engine.render(&mut l, &mut r);
                el += energy(&l);
                er += energy(&r);
            }
            (el, er)
        };
        let (l, r) = beat(serde_json::json!([]));
        assert!(l > 0.1 && (l - r).abs() < 0.01 * l, "{k}: in the middle, {l} {r}");
        let (l, r) = beat(serde_json::json!([{ "key": SNARE, "pan": 1 }]));
        assert!(l < 0.05 * r, "{k}: on the right, {l} {r}");
        let (l, r) = beat(serde_json::json!([]));
        assert!((l - r).abs() < 0.02 * l, "{k}: back in the middle, {l} {r}");
    }
}

/// A piece set back while its note rings (review): its voice, left on the channel it had, is let go then, rather than
/// ringing on (GeneralUser's open hat, which a note-off shortens) because its note-off now goes to the drum channel
#[test]
fn a_piece_set_back_while_it_rings_lets_its_note_go() {
    let Some(bank) = bank() else { return };
    let tail = |reset: bool, off: bool| {
        let mut s = kit(&bank, Some(&with(OPEN_HAT, -3.0, 0.5)));
        let _ = play(&mut s, &[OPEN_HAT], 0.2);
        if reset {
            s.set_pieces(&Pieces::default());
        }
        // The note's end, as the song sends it
        if off {
            s.note_off(OPEN_HAT);
        }
        let (l, _) = play(&mut s, &[], 3.0);
        energy(&l[(1.0 * SR) as usize..])
    };
    let (rings, let_go) = (tail(false, false), tail(false, true));
    if let_go > 0.8 * rings {
        eprintln!("this SoundFont's open hat doesn't answer a note-off: nothing to tell");
        return;
    }
    let reset = tail(true, true);
    assert!(reset < 0.8 * rings, "set back: {reset}, let go on its own channel {let_go}, ringing {rings}");
}
