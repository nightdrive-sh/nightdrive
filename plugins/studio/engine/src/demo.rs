// Studio's demo song, made in code (#5352): `nightstudio-engine demo FILE` writes it, the window opens it as a new
// user's first song (and Demo song in your songs writes it again), and rendering it is the engine's quick test that
// every instrument sounds: the 808 and 909 machines, the synth, the FM synth and a SoundFont instrument.
// A synthwave song in A minor at 108 BPM, framed in sections: the verses keep the first demo's Am F C G and its melody
// (bench_demo.rs), the chorus and the break are their own. Driving eighth-note bass, big short-roomed snares, a wide
// pad, an FM arpeggio in sixteenths, SoundFont strings and a lead through a dotted-eighth delay and a hall.
use crate::project::{Effect, FmParams, Kind, Note, Project, ReverbParams, SoundParams, SynthParams, Track};
use serde_json::{json, Value};

const TEMPO: f64 = 108.0;
const SECTIONS: [(&str, usize); 7] =
    [("Intro", 4), ("Verse", 8), ("Chorus", 8), ("Verse", 8), ("Break", 4), ("Chorus", 8), ("Outro", 4)];

/// Each section's chords, a bar each
fn progression(section: &str) -> &'static [&'static str] {
    match section {
        "Intro" => &["Am", "F", "C", "G"],
        "Verse" => &["Am", "Am", "F", "F", "C", "C", "G", "G"],
        "Chorus" => &["F", "G", "Em", "Am", "F", "G", "E", "E"],
        "Break" => &["F", "G", "Am", "E"],
        _ => &["Am", "F", "Am", "Am"],
    }
}

/// A chord: its bass root (played an octave lower: the bass is at octave −1) and the pad's triad
fn chord(name: &str) -> (u8, [u8; 3]) {
    match name {
        "Am" => (45, [57, 60, 64]),
        "F" => (41, [57, 60, 65]),
        "C" => (48, [55, 60, 64]),
        "G" => (43, [55, 59, 62]),
        "Em" => (40, [55, 59, 64]),
        _ => (40, [56, 59, 64]), // E major: the harmonic minor's G♯ leads home to A
    }
}

/// The first demo's melody, over the verse's Am F C G: (beat, length, key)
#[rustfmt::skip]
const VERSE_MELODY: [(f64, f64, u8); 21] = [
    (0.0, 1.0, 76), (1.0, 0.5, 74), (1.5, 0.5, 72), (2.0, 2.0, 69), (6.0, 0.5, 72), (6.5, 0.5, 74), (7.0, 1.0, 76),
    (8.0, 1.5, 77), (9.5, 0.5, 76), (10.0, 2.0, 72), (14.0, 1.0, 69), (15.0, 1.0, 72), (16.0, 1.0, 76),
    (17.0, 1.0, 79), (18.0, 2.0, 76), (22.0, 1.0, 74), (23.0, 1.0, 72), (24.0, 1.5, 74), (25.5, 0.5, 71),
    (26.0, 2.0, 67), (30.0, 2.0, 69),
];
/// The chorus's own, over F G Em Am F G E E
#[rustfmt::skip]
const CHORUS_MELODY: [(f64, f64, u8); 27] = [
    (0.0, 1.5, 81), (1.5, 0.5, 79), (2.0, 1.0, 77), (3.0, 1.0, 76),
    (4.0, 1.5, 74), (5.5, 0.5, 76), (6.0, 1.5, 79), (7.5, 0.5, 77),
    (8.0, 1.5, 76), (9.5, 0.5, 74), (10.0, 1.0, 71), (11.0, 1.0, 74),
    (12.0, 2.5, 76), (14.5, 0.5, 74), (15.0, 1.0, 72),
    (16.0, 1.5, 81), (17.5, 0.5, 79), (18.0, 1.0, 77), (19.0, 1.0, 81),
    (20.0, 1.5, 83), (21.5, 0.5, 81), (22.0, 2.0, 79),
    (24.0, 1.5, 80), (25.5, 0.5, 81), (26.0, 1.0, 83), (27.0, 1.0, 80),
    (28.0, 3.75, 76),
];
/// The outro's last words: the verse's opening, coming to rest on A
const OUTRO_MELODY: [(f64, f64, u8); 4] = [(0.0, 1.0, 76), (1.0, 0.5, 74), (1.5, 0.5, 72), (2.0, 6.0, 69)];

// General MIDI drum keys, as drums.rs reads them
const KICK: u8 = 36;
const SNARE: u8 = 38;
const CLAP: u8 = 39;
const HAT: u8 = 42;
const OPEN_HAT: u8 = 46;
const CRASH: u8 = 49;
const TOMS: [u8; 4] = [50, 48, 47, 45]; // high to low

fn push(out: &mut Vec<Note>, t: f64, len: f64, key: u8, vel: i32) {
    out.push(Note { t, len, key, vel: vel.clamp(1, 127) as u8, fx: 0 });
}

/// One bar on every track but the pad and strings (which hold their chords across bars) and the lead
struct Parts {
    drums: Vec<Note>,
    snare: Vec<Note>,
    bass: Vec<Note>,
    arp: Vec<Note>,
}

fn bar(p: &mut Parts, t0: f64, section: &str, i: usize, chord_name: &str, next: Option<&str>) {
    let (root, tri) = chord(chord_name);
    // The 808: crashes, kicks, hats and the fills' toms
    let d = &mut p.drums;
    if matches!(section, "Verse" | "Chorus") && i == 0 {
        push(d, t0, 1.0, CRASH, 110);
    }
    if section == "Chorus" && i == 4 {
        push(d, t0, 1.0, CRASH, 96);
    }
    match section {
        "Intro" if i >= 2 => {
            if i == 2 {
                push(d, t0, 0.5, KICK, 100);
            }
            for e in 0..if i == 2 { 8 } else { 4 } {
                push(d, t0 + e as f64 * 0.5, 0.25, HAT, if e % 2 == 1 { 70 } else { 85 });
            }
            if i == 3 {
                for s in 0..8 {
                    push(d, t0 + 2.0 + s as f64 * 0.25, 0.25, TOMS[s / 2], 85 + s as i32 * 4);
                }
            }
        }
        "Verse" => {
            let odd = i % 2 == 1;
            for k in [0.0, 2.0] {
                push(d, t0 + k, 0.5, KICK, 112);
            }
            if odd {
                push(d, t0 + 2.5, 0.5, KICK, 112);
            }
            for e in 0..8 {
                if odd && e == 7 {
                    push(d, t0 + 3.5, 0.5, OPEN_HAT, 80);
                } else {
                    push(d, t0 + e as f64 * 0.5, 0.25, HAT, if e % 2 == 0 { 88 } else { 62 });
                }
            }
        }
        "Chorus" => {
            // Its last bar leaves room for a fill when another section follows
            let fill = i == 7 && next.is_some_and(|s| s != "Chorus");
            for k in 0..if fill { 3 } else { 4 } {
                push(d, t0 + k as f64, 0.5, KICK, 116);
            }
            for e in 0..if fill { 6 } else { 8 } {
                if e % 2 == 1 {
                    push(d, t0 + e as f64 * 0.5, 0.5, OPEN_HAT, 78);
                } else {
                    push(d, t0 + e as f64 * 0.5, 0.25, HAT, 90);
                }
            }
            if fill {
                for (s, &k) in TOMS.iter().enumerate() {
                    push(d, t0 + 3.0 + s as f64 * 0.25, 0.25, k, 96 + s as i32 * 6);
                }
            }
        }
        "Break" if i < 2 => push(d, t0, 1.0, KICK, 96),
        "Outro" if i == 0 => {
            push(d, t0, 1.0, KICK, 116);
            push(d, t0, 1.0, CRASH, 110);
        }
        _ => {}
    }

    // The 909's snare (and clap in the choruses) on 2 and 4, a pickup into the chorus, a roll out of the break
    let s = &mut p.snare;
    if matches!(section, "Verse" | "Chorus") {
        for k in [1.0, 3.0] {
            push(s, t0 + k, 0.5, SNARE, 112);
            if section == "Chorus" {
                push(s, t0 + k, 0.5, CLAP, 100);
            }
        }
        if section == "Verse" && i == 7 {
            for n in 0..3 {
                push(s, t0 + 3.25 + n as f64 * 0.25, 0.25, SNARE, 80 + n * 12);
            }
        }
    }
    if section == "Break" && i == 3 {
        for n in 0..16 {
            push(s, t0 + n as f64 * 0.25, 0.25, SNARE, 40 + n * 5);
        }
    }

    // The bass: eighths with octave jumps, quieter as it comes in; long notes in the break and at the end
    let b = &mut p.bass;
    match section {
        "Break" => push(b, t0, 3.9, root, 100),
        "Outro" if i == 2 => push(b, t0, 7.5, root, 100),
        "Outro" if i == 3 => {}
        "Intro" if i < 2 => {}
        _ => {
            let soft = if section == "Intro" { 20 } else { 0 };
            for e in 0..8 {
                let up = if section == "Chorus" { e == 3 || e == 7 } else { e == 6 };
                push(
                    b,
                    t0 + e as f64 * 0.5,
                    0.42,
                    root + if up { 12 } else { 0 },
                    (if e % 2 == 0 { 100 } else { 86 }) - soft,
                );
            }
        }
    }

    // The arpeggio: sixteenths up and down the chord, an octave over the pad, each beat's first a little harder;
    // it swells through the intro and fades out through the outro
    if !(section == "Outro" && i == 3) {
        let a = tri.map(|k| k + 12);
        let seq = [a[0], a[1], a[2], a[0] + 12, a[1] + 12, a[0] + 12, a[2], a[1]];
        let base = match section {
            "Intro" => 52 + i as i32 * 8,
            "Verse" => 62,
            "Chorus" => 82,
            "Break" => 70,
            _ => 66 - i as i32 * 12,
        };
        for n in 0..16 {
            push(&mut p.arp, t0 + n as f64 * 0.25, 0.22, seq[n % 8], base + if n % 4 == 0 { 14 } else { 0 });
        }
    }
}

fn fx(kind: &str, params: Value) -> Effect {
    let params = params.as_object().map(|m| m.clone().into_iter().collect()).unwrap_or_default();
    Effect { kind: kind.into(), on: true, params, extra: Default::default() }
}

pub fn song() -> Project {
    // Every bar's section, its place in it and its chord
    let mut bars: Vec<(&str, usize, &str)> = Vec::new();
    let mut sections = Vec::new();
    for (name, len) in SECTIONS {
        sections.push(json!({ "name": name, "start": bars.len() * 4, "len": len * 4 }));
        for i in 0..len {
            bars.push((name, i, progression(name)[i]));
        }
    }
    let start = |name: &str, nth: usize| {
        let mut at = 0;
        SECTIONS
            .iter()
            .filter_map(|&(s, len)| {
                at += len;
                (s == name).then_some((at - len) as f64 * 4.0)
            })
            .nth(nth)
    };

    let mut p = Parts { drums: Vec::new(), snare: Vec::new(), bass: Vec::new(), arp: Vec::new() };
    for (b, &(section, i, name)) in bars.iter().enumerate() {
        bar(&mut p, b as f64 * 4.0, section, i, name, bars.get(b + 1).map(|x| x.0));
    }

    // The pad holds each chord until it changes, its root doubled an octave up in the choruses and the break, where
    // the SoundFont's synth strings join it over the top
    let (mut pad, mut strings) = (Vec::new(), Vec::new());
    let mut b = 0;
    while b < bars.len() {
        let (section, _, name) = bars[b];
        let mut e = b + 1;
        while e < bars.len() && bars[e].2 == name && bars[e].0 == section {
            e += 1;
        }
        let (_, tri) = chord(name);
        let (t, len) = (b as f64 * 4.0, (e - b) as f64 * 4.0 - 0.1);
        let vel = match section {
            "Intro" => 72,
            "Verse" => 70,
            "Chorus" => 86,
            "Break" => 84,
            _ => 74,
        };
        let full = matches!(section, "Chorus" | "Break");
        for k in tri.iter().copied().chain(full.then_some(tri[0] + 12)) {
            push(&mut pad, t, len, k, vel);
        }
        if full {
            push(&mut strings, t, len, tri[1] + 12, 74);
            push(&mut strings, t, len, tri[2] + 12, 74);
        }
        b = e;
    }

    let mut lead = Vec::new();
    for (name, melody, vel) in [("Verse", &VERSE_MELODY[..], 100), ("Chorus", &CHORUS_MELODY[..], 108)] {
        for s in (0..).map_while(|k| start(name, k)) {
            for &(t, len, key) in melody {
                push(&mut lead, s + t, len, key, vel);
            }
        }
    }
    let outro = start("Outro", 0).unwrap_or(0.0);
    for &(t, len, key) in &OUTRO_MELODY {
        push(&mut lead, outro + t, len, key, 96);
    }

    let track = |id: u32, name: &str, kind: Kind, notes: Vec<Note>| Track {
        id,
        name: name.into(),
        kind,
        notes,
        ..Track::default()
    };
    let punchy = || fx("compressor", json!({ "amount": 0.62, "punch": 0.7, "release": 0.25, "mix": 1.0 }));
    let hall = || fx("reverb", json!({ "size": 0.8, "decay": 0.65, "tone": 0.5, "mix": 0.3 }));
    let synth = SynthParams::default;
    let tracks = vec![
        Track {
            kit: "808".into(),
            volume: 0.74,
            reverb: 0.06,
            effects: vec![punchy(), fx("drive", json!({ "drive": 0.25, "tone": 0.65, "character": 0.0, "mix": 1.0 }))],
            ..track(1, "Drums", Kind::Drums, p.drums)
        },
        // The big snare of the style: a large room that stops short, after a compressor
        Track {
            kit: "909".into(),
            volume: 0.5,
            reverb: 0.0,
            effects: vec![punchy(), fx("reverb", json!({ "size": 0.85, "decay": 0.22, "tone": 0.65, "mix": 0.42 }))],
            ..track(2, "Snare", Kind::Drums, p.snare)
        },
        Track {
            synth: SynthParams {
                wave: 0.67,
                bright: 0.34,
                shape: 0.2,
                length: 0.3,
                width: 0.15,
                motion: 0.0,
                bite: 0.5,
                sub: 0.45,
                resonance: 0.3,
                octave: -1,
                mono: true,
                ..synth()
            },
            volume: 0.94,
            reverb: 0.0,
            effects: vec![fx("drive", json!({ "drive": 0.35, "tone": 0.5, "character": 0.12, "mix": 0.75 }))],
            ..track(3, "Bass", Kind::Synth, p.bass)
        },
        Track {
            synth: SynthParams {
                wave: 0.67,
                bright: 0.4,
                shape: 0.9,
                length: 0.65,
                width: 0.9,
                motion: 0.3,
                bite: 0.0,
                ..synth()
            },
            volume: 0.65,
            reverb: 0.08,
            pan: -0.1,
            effects: vec![fx("chorus", json!({ "depth": 0.6, "speed": 0.25, "width": 1.0, "mix": 0.5 })), hall()],
            ..track(4, "Pad", Kind::Synth, pad)
        },
        Track {
            fm: FmParams {
                tone: 0.45,
                shape: 0.0,
                bell: 0.0,
                length: 0.3,
                bite: 0.7,
                width: 0.5,
                motion: 0.0,
                ..Default::default()
            },
            volume: 0.58,
            reverb: 0.1,
            pan: 0.2,
            effects: vec![fx(
                "delay",
                json!({ "time": 0.3, "feedback": 0.5, "tone": 0.6, "spread": 1.0, "mix": 0.25 }),
            )],
            ..track(5, "Arp", Kind::Fm, p.arp)
        },
        Track {
            program: 50, // General MIDI's Synth Strings 1
            sound: SoundParams { bright: 0.7, attack: 0.35, release: 0.35, ..Default::default() },
            volume: 0.66,
            reverb: 0.4,
            pan: -0.25,
            ..track(6, "Strings", Kind::Sampled, strings)
        },
        Track {
            synth: SynthParams {
                wave: 0.75,
                bright: 0.62,
                shape: 0.45,
                length: 0.5,
                width: 0.45,
                motion: 0.2,
                bite: 0.35,
                glide: 0.15,
                mono: true,
                ..synth()
            },
            volume: 0.77,
            reverb: 0.05,
            effects: vec![
                fx("delay", json!({ "time": 0.5, "feedback": 0.45, "tone": 0.55, "spread": 0.5, "mix": 0.3 })),
                hall(),
            ],
            ..track(7, "Lead", Kind::Synth, lead)
        },
    ];
    let mut song = Project {
        name: "First song".into(),
        tempo: TEMPO,
        bars: bars.len() as u32,
        reverb: ReverbParams { size: 0.7, tone: 0.5 },
        tracks,
        ..Project::default()
    };
    // The window's own keys, which the engine keeps without reading: the sections' strip and the roll's scale
    song.extra.insert("sections".into(), Value::Array(sections));
    song.extra.insert("scale".into(), json!({ "root": 9, "mode": "minor" }));
    song
}
