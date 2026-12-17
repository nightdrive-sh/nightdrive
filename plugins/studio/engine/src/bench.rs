// `nightstudio-engine bench [SONG]`: how much of its time the audio thread needs, so a change to the sound can be
// compared with before (#5317). The song (or a heavy one made here: twelve tracks of every instrument, every effect kind
// on them) is played through the live engine's render, one sound card buffer at a time, and timed: each buffer against
// its budget (its length in time, 2.7 ms for 128 frames at 48 kHz), the ones over it (each an underrun, heard as a
// click, on a sound card), what the render allocated or waited on (none is allowed), and how much faster than real
// time an export renders it.
use crate::alloc_count;
use crate::control::Control;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::project::{Effect, FmParams, Kind, Note, Project, SynthParams, Track};
use crate::render;
use crate::sampled::SoundBank;
use serde_json::{json, Value};
use std::sync::Arc;
use std::time::Instant;

const SAMPLE_RATE: f32 = 48000.0;
/// Played before the timing starts: the song sent, its first notes sized
const WARMUP_SECS: f64 = 0.5;

/// One buffer size's numbers
pub struct Stats {
    pub frames: usize,
    pub buffers: usize,
    pub budget_us: f64,
    pub avg_us: f64,
    pub p99_us: f64,
    pub worst_us: f64,
    /// Buffers that took longer than their budget
    pub over: usize,
    pub allocs: usize,
    pub frees: usize,
    /// The thread put to sleep (a lock, a blocking call) while rendering
    pub waits: u64,
    /// Samples that weren't numbers (NaN, infinity) in the output
    pub not_finite: usize,
    pub peak: f32,
    /// Seconds of sound a second of the thread's time
    pub realtime: f64,
}

impl Stats {
    pub fn json(&self) -> Value {
        json!({
            "frames": self.frames, "buffers": self.buffers, "budgetUs": self.budget_us, "avgUs": self.avg_us,
            "p99Us": self.p99_us, "worstUs": self.worst_us, "over": self.over, "allocs": self.allocs,
            "frees": self.frees, "waits": self.waits, "notFinite": self.not_finite, "peak": self.peak,
            "realtime": self.realtime,
        })
    }
}

fn n(t: f64, len: f64, key: u8, vel: u8) -> Note {
    Note { t, len, key, vel, fx: 0 }
}

fn fx(kinds: &[&str]) -> Vec<Effect> {
    kinds
        .iter()
        .map(|k| Effect { kind: (*k).into(), on: true, params: Default::default(), extra: Default::default() })
        .collect()
}

/// A heavy song: the first demo song's parts (bench_demo.rs) and more on twelve tracks (two drum kits, one of them
/// recorded, four synths, two FM, three SoundFont instruments), two or three effects on each and every kind among them,
/// every track in the shared reverb and some in its delay. Many voices at once: chords on the pads, strings and keys,
/// a sixteenth-note arpeggio.
pub fn heavy() -> Project {
    let demo = crate::bench_demo::song();
    let part = |name: &str| demo.tracks.iter().find(|t| t.name == name).map(|t| t.notes.clone()).unwrap_or_default();
    let (drums, bass, pad, keys, lead) = (part("Drums"), part("Bass"), part("Pad"), part("Keys"), part("Lead"));
    // A sixteenth-note arpeggio over the pad's chords, two octaves up and down
    let mut arp = Vec::new();
    for chord in pad.chunks(3) {
        for i in 0..32 {
            let up = if (i / 3) % 2 == 0 { 12 } else { 24 };
            arp.push(n(chord[0].t + i as f64 * 0.25, 0.2, chord[i % chord.len()].key + up, 90));
        }
    }
    // The pad's chords struck on every beat, a voice more for the e-piano
    let mut epiano = Vec::new();
    for chord in pad.chunks(3) {
        for beat in 0..8 {
            for (k, note) in chord.iter().enumerate() {
                epiano.push(n(chord[0].t + beat as f64, 0.8, note.key + if k == 0 { 12 } else { 0 }, 80));
            }
            epiano.push(n(chord[0].t + beat as f64, 0.8, chord[0].key - 12, 70));
        }
    }
    let bell: Vec<Note> = lead.iter().map(|x| n(x.t, x.len, x.key + 12, 80)).collect();
    // Two-bar chords an octave apart: six voices held at once
    let wide: Vec<Note> =
        pad.iter().flat_map(|x| [n(x.t, x.len, x.key - 12, 70), n(x.t, x.len, x.key + 12, 60)]).collect();
    let low: Vec<Note> = bass.iter().map(|x| n(x.t, x.len, x.key, x.vel)).collect();

    let track = |id: u32, name: &str, kind: Kind, notes: &[Note], effects: &[&str]| Track {
        id,
        name: name.into(),
        kind,
        notes: notes.to_vec(),
        effects: fx(effects),
        reverb: 0.2,
        delay: if id.is_multiple_of(3) { 0.25 } else { 0.0 },
        volume: 0.5,
        ..Track::default()
    };
    let synth = |length: f32, width: f32, motion: f32| SynthParams { length, width, motion, ..SynthParams::default() };
    let tracks = vec![
        Track { kit: "808".into(), ..track(1, "Drums", Kind::Drums, &drums, &["compressor", "eq"]) },
        Track { kit: "gm:0".into(), ..track(2, "Kit", Kind::Drums, &drums, &["drive", "reverb"]) },
        Track {
            synth: SynthParams { mono: true, sub: 0.5, ..synth(0.35, 0.1, 0.0) },
            ..track(3, "Bass", Kind::Synth, &bass, &["drive", "filter", "compressor"])
        },
        Track { synth: synth(0.9, 0.85, 0.3), ..track(4, "Pad", Kind::Synth, &pad, &["chorus", "phaser", "reverb"]) },
        Track { synth: synth(0.55, 0.4, 0.15), ..track(5, "Lead", Kind::Synth, &lead, &["delay", "flanger"]) },
        Track { synth: synth(0.3, 0.6, 0.0), ..track(6, "Arp", Kind::Synth, &arp, &["bitcrusher", "delay", "eq"]) },
        Track { fm: FmParams::default(), ..track(7, "E-piano", Kind::Fm, &epiano, &["chorus", "reverb"]) },
        Track {
            fm: FmParams { bell: 0.8, length: 0.7, ..FmParams::default() },
            ..track(8, "Bell", Kind::Fm, &bell, &["delay", "reverb"])
        },
        Track { program: 0, ..track(9, "Piano", Kind::Sampled, &keys, &["eq", "compressor"]) },
        Track { program: 48, ..track(10, "Strings", Kind::Sampled, &pad, &["phaser", "reverb"]) },
        Track { program: 33, ..track(11, "Bass 2", Kind::Sampled, &low, &["filter", "drive"]) },
        Track { synth: synth(1.0, 1.0, 0.5), ..track(12, "Wide", Kind::Synth, &wide, &["flanger", "delay", "reverb"]) },
    ];
    Project { name: "Heavy".into(), tracks, ..demo }
}

/// The calling thread's voluntary context switches so far: each a wait (a lock taken by another, a blocking call)
fn waits() -> u64 {
    std::fs::read_to_string("/proc/thread-self/status")
        .ok()
        .and_then(|s| {
            s.lines().find_map(|l| l.strip_prefix("voluntary_ctxt_switches:")).and_then(|v| v.trim().parse().ok())
        })
        .unwrap_or(0)
}

/// The song played round its whole length for `secs`, `frames` at a time, through the live engine's render
pub fn run(p: &Project, bank: Option<Arc<SoundBank>>, frames: usize, secs: f64) -> Stats {
    let (ce, ee) = engine::link();
    let mut engine = Engine::new(SAMPLE_RATE, ee, Arc::new(Shared::default()));
    let mut control = Control::new(ce, SAMPLE_RATE, bank);
    let mut song = p.clone();
    song.loop_start = 0.0;
    song.loop_end = p.song_beats().max(1.0);
    control.set_project(&song);
    control.send(Cmd::Play(0.0));
    let (mut l, mut r) = (vec![0f32; frames], vec![0f32; frames]);
    for _ in 0..(WARMUP_SECS * SAMPLE_RATE as f64 / frames as f64) as usize {
        engine.render(&mut l, &mut r);
    }
    control.sweep();

    let buffers = ((secs * SAMPLE_RATE as f64 / frames as f64) as usize).max(1);
    // Room for every time before the count starts: pushing then never allocates
    let mut times: Vec<f64> = Vec::with_capacity(buffers);
    let (mut not_finite, mut peak) = (0usize, 0f32);
    let before = waits();
    let ((), allocs, frees) = alloc_count::count(|| {
        for _ in 0..buffers {
            let t0 = Instant::now();
            engine.render(&mut l, &mut r);
            times.push(t0.elapsed().as_secs_f64() * 1e6);
            for v in l.iter().chain(r.iter()) {
                if v.is_finite() {
                    peak = peak.max(v.abs());
                } else {
                    not_finite += 1;
                }
            }
        }
    });
    let waits = waits().saturating_sub(before);
    let budget_us = frames as f64 / SAMPLE_RATE as f64 * 1e6;
    let total: f64 = times.iter().sum();
    let over = times.iter().filter(|&&t| t > budget_us).count();
    times.sort_by(f64::total_cmp);
    let p99 = times[((times.len() as f64 * 0.99) as usize).min(times.len() - 1)];
    Stats {
        frames,
        buffers,
        budget_us,
        avg_us: total / buffers as f64,
        p99_us: p99,
        worst_us: *times.last().unwrap_or(&0.0),
        over,
        allocs,
        frees,
        waits,
        not_finite,
        peak,
        realtime: buffers as f64 * budget_us / total.max(1e-9),
    }
}

/// Where the time goes: each track alone, with and without its effects, and the song without any track (the shared
/// reverb and delay, the limiter): the average µs a buffer of `frames`
pub fn each(p: &Project, bank: Option<Arc<SoundBank>>, frames: usize, secs: f64) -> Vec<(String, f64, f64)> {
    let alone = |tracks: Vec<Track>| run(&Project { tracks, ..p.clone() }, bank.clone(), frames, secs).avg_us;
    let mut out = vec![("(no tracks)".to_string(), alone(vec![]), 0.0)];
    for t in &p.tracks {
        let dry = Track { effects: vec![], ..t.clone() };
        let name = format!(
            "{} ({:?}: {})",
            t.name,
            t.kind,
            t.effects.iter().map(|e| e.kind.as_str()).collect::<Vec<_>>().join(" ")
        );
        out.push((name, alone(vec![dry]), alone(vec![t.clone()])));
    }
    out
}

/// An export of the song (render.rs, as Export and `render` do it): seconds of sound and how many times real time
pub fn export(p: &Project, bank: Option<Arc<SoundBank>>) -> (f64, f64) {
    let t0 = Instant::now();
    let samples = render::render(p, bank);
    let wall = t0.elapsed().as_secs_f64();
    let secs = samples.len() as f64 / 2.0 / render::SAMPLE_RATE as f64;
    (secs, secs / wall.max(1e-9))
}

/// The command: `bench [SONG] [--secs N] [--frames 128,256] [--json] [--each] [--live] [--save FILE]`
pub fn main(args: &[String]) -> Result<(), String> {
    let mut song: Option<&str> = None;
    let (mut secs, mut sizes, mut as_json, mut by_track, mut live) = (20.0, vec![128usize, 256], false, false, false);
    let mut save: Option<String> = None;
    let mut it = args.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--secs" => secs = it.next().and_then(|v| v.parse().ok()).ok_or("--secs needs a number")?,
            "--frames" => {
                sizes = it
                    .next()
                    .map(|v| v.split(',').filter_map(|x| x.parse().ok()).filter(|&f| f > 0).collect())
                    .filter(|v: &Vec<usize>| !v.is_empty())
                    .ok_or("--frames needs sizes, as 128,256")?
            }
            "--json" => as_json = true,
            "--each" => by_track = true,
            "--live" => live = true,
            "--save" => save = Some(it.next().ok_or("--save needs a file")?.clone()),
            s if !s.starts_with('-') && song.is_none() => song = Some(s),
            other => return Err(format!("unknown argument {other}")),
        }
    }
    let p = match song {
        Some(path) => std::fs::read_to_string(path)
            .map_err(|e| e.to_string())
            .and_then(|s| serde_json::from_str::<Project>(&s).map_err(|e| e.to_string()))
            .map_err(|e| format!("{path}: {e}"))?,
        None => heavy(),
    };
    if let Some(path) = save {
        return crate::serve::save(&path, &p).map_err(|e| format!("{path}: {e}"));
    }
    if live {
        // Only the live engine's numbers: its own process, in real time
        let v = crate::bench_live::live(&p, secs)?;
        if as_json {
            println!("{v}");
        } else {
            let e = &v["engine"];
            println!("{}: the engine (serve) playing it for {secs} s into the null output", p.name);
            println!(
                "CPU {:.1} % of a core (its whole process); callbacks avg {:.0} µs, worst {:.0} µs, load {:.1} %, over budget {}",
                v["cpuPercent"].as_f64().unwrap_or(0.0),
                e["avgUs"].as_f64().unwrap_or(0.0),
                e["worstUs"].as_f64().unwrap_or(0.0),
                e["load"].as_f64().unwrap_or(0.0) * 100.0,
                e["over"]
            );
            println!(
                "to the window: {} events/s, {:.0} bytes/s",
                v["eventsPerSec"],
                v["bytesPerSec"].as_f64().unwrap_or(0.0)
            );
        }
        return Ok(());
    }
    let bank = SoundBank::find().map(Arc::new);
    if by_track {
        println!("µs a {}-frame buffer, each track alone: its instrument, then with its effects", sizes[0]);
        for (name, dry, wet) in each(&p, bank, sizes[0], secs) {
            println!("{dry:>8.1} {wet:>8.1}  {name}");
        }
        return Ok(());
    }
    let effects: usize = p.tracks.iter().map(|t| t.effects.len()).sum();
    let font = bank.as_ref().map(|b| b.name.clone());
    let rows: Vec<Stats> = sizes.iter().map(|&f| run(&p, bank.clone(), f, secs)).collect();
    let (song_secs, x) = export(&p, bank);
    if as_json {
        let rows: Vec<Value> = rows.iter().map(Stats::json).collect();
        let out = json!({"song": p.name, "tracks": p.tracks.len(), "effects": effects, "soundfont": font,
            "secs": secs, "buffers": rows, "export": {"secs": song_secs, "realtime": x}});
        println!("{out}");
        return Ok(());
    }
    println!(
        "{}: {} tracks, {} effects, SoundFont {}; {secs} s at {} Hz",
        p.name,
        p.tracks.len(),
        effects,
        font.as_deref().unwrap_or("none (its tracks on the synth)"),
        SAMPLE_RATE
    );
    println!("frames  budget    avg       p99       worst     load avg/worst  over  allocs  waits  NaN  ×realtime");
    for s in &rows {
        println!(
            "{:<7} {:>6.0} µs {:>6.0} µs {:>6.0} µs {:>6.0} µs {:>6.1} %/{:>5.1} %  {:>4}  {:>6}  {:>5}  {:>3}  {:>8.1}",
            s.frames,
            s.budget_us,
            s.avg_us,
            s.p99_us,
            s.worst_us,
            s.avg_us / s.budget_us * 100.0,
            s.worst_us / s.budget_us * 100.0,
            s.over,
            s.allocs + s.frees,
            s.waits,
            s.not_finite,
            s.realtime
        );
    }
    println!("export: {song_secs:.1} s of song at {x:.1}× real time");
    if rows.iter().any(|s| s.peak < 1e-4) {
        println!("warning: the song was silent");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::fx_kinds::ALL;

    #[test]
    fn the_heavy_song_has_every_effect_kind_and_many_tracks() {
        let p = heavy();
        assert!(p.tracks.len() >= 8);
        let kinds: Vec<&str> = p.tracks.iter().flat_map(|t| t.effects.iter().map(|e| e.kind.as_str())).collect();
        for k in ALL {
            assert!(kinds.contains(&k.id()), "{} in the heavy song", k.id());
        }
        for kind in [Kind::Drums, Kind::Synth, Kind::Fm, Kind::Sampled] {
            assert!(p.tracks.iter().any(|t| t.kind == kind), "{kind:?}");
        }
    }

    // The bench's own checks on its numbers: a heavy song plays, every sample a number, and its render neither
    // allocates nor frees, nor waits
    #[test]
    fn a_heavy_song_renders_without_allocating_or_a_nan() {
        let s = run(&heavy(), None, 256, 2.0);
        assert!(s.peak > 0.01, "it plays: peak {}", s.peak);
        assert_eq!(s.not_finite, 0);
        assert_eq!((s.allocs, s.frees), (0, 0), "allocations and frees in the render");
        assert!(s.avg_us > 0.0 && s.worst_us >= s.p99_us && s.p99_us > 0.0);
    }
}
