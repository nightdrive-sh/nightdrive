// A keyboard's pitch wheel through the engine's MIDI path (#5372): the bytes a keyboard sends, read as midi.rs reads
// them, routed as serve.rs routes them, played by the engine. The held note follows the wheel on the synth, the FM
// synth and a SoundFont instrument, ±2 semitones at its ends and in tune again at its centre, sliding there rather
// than jumping; a SoundFont drum kit doesn't bend.
use crate::control::Control;
use crate::dsp::WheelBend;
use crate::engine::{self, Engine, Shared};
use crate::midi;
use crate::project::{Kind, Project, Track};
use crate::sampled::SoundBank;
use crate::serve::{on_midi, Held};
use std::sync::Arc;

const SR: f32 = 48000.0;
const BLOCK: usize = 32;
const PICKED: u32 = 1;
/// A3: its period (about 218 samples) is long enough to measure finely and short enough for a quick window
const KEY: u8 = 57;
/// A SoundFont instrument that holds its note steady (Calliope Lead), as sampled_test.rs's
const PROGRAM: u8 = 82;
/// What is measured after a wheel's move: its glide (30 ms) well over, and enough periods to average beating voices
const SETTLE: f32 = 0.15;
const WINDOW: usize = 4096;

struct Rig {
    engine: Engine,
    control: Control,
    held: Held,
}

impl Rig {
    fn new(kind: Kind, kit: &str, bank: Option<Arc<SoundBank>>) -> Self {
        let (ce, ee) = engine::link();
        let engine = Engine::new(SR, ee, Arc::new(Shared::default()));
        let mut control = Control::new(ce, SR, bank);
        let track =
            Track { id: PICKED, kind, kit: kit.into(), program: PROGRAM, reverb: 0.0, delay: 0.0, ..Track::default() };
        control.set_project(&Project { bars: 1, tracks: vec![track], ..Project::default() });
        Rig { engine, control, held: Held::new() }
    }

    /// The bytes as an input sends them, to the picked track as the engine's MIDI path sends them
    fn midi(&mut self, bytes: &[u8]) {
        let m = midi::parse(bytes, false, false).expect("a message Studio reads");
        let (cmd, _) = on_midi(0, m, Some(PICKED), None, &mut self.held, 0.0);
        if let Some(cmd) = cmd {
            self.control.send(cmd);
        }
    }

    fn play(&mut self, secs: f32) -> Vec<f32> {
        let (mut l, mut r) = ([0f32; BLOCK], [0f32; BLOCK]);
        let mut out = Vec::new();
        for _ in 0..(secs * SR) as usize / BLOCK {
            self.engine.render(&mut l, &mut r);
            out.extend_from_slice(&l);
        }
        out
    }

    /// The held note's period (samples) once the wheel has settled where `bytes` put it
    fn period_at(&mut self, bytes: &[u8]) -> f32 {
        self.midi(bytes);
        self.play(SETTLE);
        period(&self.play(WINDOW as f32 / SR + 0.01)[..WINDOW + 400])
    }
}

/// The period nearest A3's, by the lag that best repeats the sound (the least squared difference), refined between
/// samples. Only lags from 0.75 to 1.35 of A3's are looked at: ±2 semitones lie well inside, and no octave does.
fn period(x: &[f32]) -> f32 {
    let nominal = SR / (440.0 * 2f32.powf((KEY as f32 - 69.0) / 12.0));
    let diff = |lag: usize| (0..WINDOW).map(|i| (x[i] - x[i + lag]).powi(2)).sum::<f32>();
    let (lo, hi) = ((nominal * 0.75) as usize, (nominal * 1.35) as usize);
    let best = (lo..=hi).min_by(|&a, &b| diff(a).total_cmp(&diff(b))).unwrap();
    let (a, b, c) = (diff(best - 1), diff(best), diff(best + 1));
    best as f32 + 0.5 * (a - c) / (a - 2.0 * b + c)
}

/// The wheel at each end and back at its centre, the held note's pitch measured each time against the unbent one
fn bends(kind: Kind, kit: &str, bank: Option<Arc<SoundBank>>) -> [f32; 3] {
    let mut rig = Rig::new(kind, kit, bank);
    rig.midi(&[0x90, KEY, 100]);
    // Past the note's attack, whose pitch is not yet steady
    rig.play(0.3);
    let plain = rig.period_at(&[0xe0, 0x00, 0x40]);
    let up = rig.period_at(&[0xe0, 0x7f, 0x7f]);
    let down = rig.period_at(&[0xe0, 0x00, 0x00]);
    let back = rig.period_at(&[0xe0, 0x00, 0x40]);
    // In semitones: a period shorter by 2^(1/12) is a semitone up
    [up, down, back].map(|p| 12.0 * (plain / p).log2())
}

fn assert_bends(kind: Kind, kit: &str, bank: Option<Arc<SoundBank>>, what: &str) {
    let [up, down, back] = bends(kind, kit, bank);
    // A tenth of a semitone either way: well under what is heard as out of tune with the bend
    assert!((up - 2.0).abs() < 0.1, "{what}: the wheel at the top bends {up} semitones");
    assert!((down + 2.0).abs() < 0.1, "{what}: the wheel at the bottom bends {down} semitones");
    assert!(back.abs() < 0.05, "{what}: the wheel back at the centre leaves it {back} semitones off");
}

#[test]
fn the_pitch_wheel_bends_the_synths_held_note_two_semitones_and_back() {
    assert_bends(Kind::Synth, "", None, "the synth");
    assert_bends(Kind::Fm, "", None, "the FM synth");
}

#[test]
fn the_pitch_wheel_bends_a_soundfont_instrument_but_not_its_drum_kit() {
    let Some(bank) = SoundBank::find().map(Arc::new) else {
        eprintln!("no SoundFont: the sampled pitch wheel's test is skipped");
        return;
    };
    assert_bends(Kind::Sampled, "", Some(bank.clone()), "a SoundFont instrument");
    // A sampled kit plays its hits by key: the wheel leaves them as they are, to the sample
    let hit = |bend: Option<&[u8]>| {
        let mut rig = Rig::new(Kind::Drums, "gm:0", Some(bank.clone()));
        if let Some(b) = bend {
            rig.midi(b);
        }
        rig.midi(&[0x90, 38, 100]);
        rig.play(0.3)
    };
    assert_eq!(hit(None), hit(Some(&[0xe0, 0x7f, 0x7f])), "a drum kit doesn't bend");
}

/// A move of the wheel slides there over a few blocks, so its 7-bit steps aren't heard as a staircase, and is all
/// there within 30 ms
#[test]
fn a_wheels_move_slides_rather_than_jumps() {
    let mut w = WheelBend::default();
    w.set(2.0);
    let first = w.next(BLOCK, SR);
    assert!(first > 0.0 && first < 0.5, "a block after the move: {first}");
    let mut at = first;
    for _ in 0..(0.03 * SR) as usize / BLOCK {
        let next = w.next(BLOCK, SR);
        assert!(next >= at, "it only rises");
        at = next;
    }
    assert!((at - 2.0).abs() < 0.01, "after 30 ms: {at}");
    w.set(9.0);
    for _ in 0..100 {
        w.next(BLOCK, SR);
    }
    assert_eq!(w.next(BLOCK, SR), 2.0, "never past the wheel's end");
}
