// Studio's first demo song (until #5352): 8 bars in A minor on drums, a synth bass, pad and lead and a SoundFont piano.
// The bench's heavy song (bench.rs) is built from its parts, so its numbers stay comparable with those taken before
// the demo became the synthwave one (demo.rs).
use crate::project::{Kind, Note, Project, SynthParams, Track};

fn n(t: f64, len: f64, key: u8, vel: u8) -> Note {
    Note { t, len, key, vel, fx: 0 }
}

fn synth(wave: f32, bright: f32, shape: f32, length: f32, width: f32, motion: f32, bite: f32) -> SynthParams {
    SynthParams { wave, bright, shape, length, width, motion, bite, ..SynthParams::default() }
}

pub fn song() -> Project {
    const BARS: u32 = 8;
    // Am F C G, two bars each: (bass root, chord)
    let chords: [(u8, [u8; 3]); 4] = [(45, [57, 60, 64]), (41, [57, 60, 65]), (48, [55, 60, 64]), (43, [55, 59, 62])];

    let mut drums = Vec::new();
    for bar in 0..BARS {
        let b = bar as f64 * 4.0;
        for (t, key) in [(0.0, 36), (1.5, 36), (2.0, 36), (1.0, 38), (3.0, 38)] {
            drums.push(n(b + t, 0.25, key, 110));
        }
        for i in 0..8 {
            drums.push(n(b + i as f64 * 0.5, 0.25, if i == 7 { 46 } else { 42 }, if i % 2 == 0 { 96 } else { 70 }));
        }
    }

    let (mut bass, mut pad, mut piano) = (Vec::new(), Vec::new(), Vec::new());
    for bar in 0..BARS {
        let (root, chord) = chords[(bar / 2) as usize % 4];
        let b = bar as f64 * 4.0;
        for (t, len, oct) in
            [(0.0, 0.75, 0), (1.0, 0.5, 0), (1.75, 0.25, 12), (2.0, 0.75, 0), (3.0, 0.5, 0), (3.5, 0.5, 12)]
        {
            bass.push(n(b + t, len, root + oct, 105));
        }
        if bar % 2 == 0 {
            for k in chord {
                pad.push(n(b, 7.75, k, 80));
            }
        }
        for (i, k) in [chord[0], chord[1], chord[2], chord[1] + 12].iter().enumerate() {
            piano.push(n(b + i as f64, 0.9, k + 12, 70));
        }
    }

    let melody = [
        (0.0, 1.0, 76),
        (1.0, 0.5, 74),
        (1.5, 0.5, 72),
        (2.0, 2.0, 69),
        (6.0, 0.5, 72),
        (6.5, 0.5, 74),
        (7.0, 1.0, 76),
        (8.0, 1.5, 77),
        (9.5, 0.5, 76),
        (10.0, 2.0, 72),
        (14.0, 1.0, 69),
        (15.0, 1.0, 72),
        (16.0, 1.0, 76),
        (17.0, 1.0, 79),
        (18.0, 2.0, 76),
        (22.0, 1.0, 74),
        (23.0, 1.0, 72),
        (24.0, 1.5, 74),
        (25.5, 0.5, 71),
        (26.0, 2.0, 67),
        (30.0, 2.0, 69),
    ];
    let lead: Vec<Note> = melody.iter().map(|&(t, len, k)| n(t, len, k, 100)).collect();

    let track = |id: u32, name: &str, kind: Kind, notes: Vec<Note>| Track {
        id,
        name: name.into(),
        kind,
        notes,
        ..Track::default()
    };
    let tracks = vec![
        Track { kit: "808".into(), volume: 0.85, reverb: 0.08, ..track(1, "Drums", Kind::Drums, drums) },
        Track {
            synth: SynthParams { sub: 0.5, mono: true, glide: 0.2, ..synth(0.67, 0.3, 0.35, 0.35, 0.1, 0.0, 0.55) },
            volume: 0.8,
            reverb: 0.02,
            ..track(2, "Bass", Kind::Synth, bass)
        },
        Track {
            synth: synth(0.67, 0.45, 0.9, 0.6, 0.85, 0.25, 0.0),
            volume: 0.55,
            reverb: 0.45,
            pan: -0.1,
            ..track(3, "Pad", Kind::Synth, pad)
        },
        Track { program: 4, volume: 0.6, reverb: 0.3, pan: 0.25, ..track(4, "Keys", Kind::Sampled, piano) },
        Track {
            synth: synth(0.85, 0.6, 0.2, 0.55, 0.4, 0.15, 0.35),
            volume: 0.6,
            reverb: 0.3,
            delay: 0.3,
            ..track(5, "Lead", Kind::Synth, lead)
        },
    ];
    Project { name: "First song".into(), tempo: 112.0, bars: BARS, tracks, ..Project::default() }
}
