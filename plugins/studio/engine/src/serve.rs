// `nightstudio-engine serve`: the engine as the window runs it, a child process spoken to in JSON lines. Commands come on
// stdin, one object a line ({"cmd": "play", "from": 0}); events go out on stdout the same way ({"ev": "pos", …}).
// Every command and event is listed in docs/protocol.md.
use crate::audio;
use crate::control::Control;
use crate::demo;
use crate::drums;
use crate::engine::{self, Cmd, Engine, Shared};
use crate::health::Watchdog;
use crate::lights::{self, Lights};
use crate::midi::{self, MidiEvent, MidiMsg};
use crate::project::{Project, Track};
use crate::render;
use crate::sampled::{SoundBank, GM_NAMES};
use crate::take::Recorder;
use serde_json::{json, Value};

// The protocol's version (docs/protocol.md), in `ready`: the window (app/Engine.qml) holds the same number and warns when
// they differ, as an engine built before an update would misread its commands. Raised with any change either side needs.
pub const PROTOCOL: u32 = 12;
use std::collections::HashMap;
use std::io::BufRead;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc;
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant};

/// How often the play position goes out while playing: enough for a smooth playhead
const POS_EVERY: Duration = Duration::from_millis(33);
/// How often an engine without a sound output looks for one
const RETRY: Duration = Duration::from_secs(5);

enum Input {
    Line(String),
    Midi(MidiEvent),
    Tick,
    Done(Value),
}

fn emit(v: Value) {
    println!("{v}");
}

fn error(message: impl std::fmt::Display) {
    emit(json!({"ev": "error", "message": message.to_string()}));
}

pub fn run() {
    let (tx, rx) = mpsc::channel::<Input>();
    let mut bank = SoundBank::find().map(Arc::new);

    let (control_ends, engine_ends) = engine::link();
    let shared = Arc::new(Shared::default());
    let s2 = shared.clone();
    let output = audio::open(move |sr| Engine::new(sr, engine_ends, s2));
    let (sr, audio_state) = match &output {
        Ok(o) => (o.sample_rate as f32, json!({"ok": true, "device": o.device})),
        Err(e) => (48000.0, json!({"ok": false, "error": e})),
    };
    let mut control = Control::new(control_ends, sr, bank.clone());
    // An audio track's input and its takes (#5318), at the output's rate
    let mut recorder = Recorder::new(shared.clone(), sr as u32);

    let mut ready = json!({"ev": "ready", "protocol": PROTOCOL, "audio": audio_state, "sampleRate": sr});
    let rows: Vec<Value> = drums::ROWS.iter().map(|(k, n)| json!({"key": k, "name": n})).collect();
    ready["drumRows"] = json!(rows);
    merge(&mut ready, bank_info(&bank));
    emit(ready);

    let t = tx.clone();
    thread::spawn(move || {
        for line in std::io::stdin().lock().lines() {
            let Ok(line) = line else { break };
            if t.send(Input::Line(line)).is_err() {
                break;
            }
        }
        // The window has gone: so does the engine, leaving a Launchkey as it was
        midi::release();
        std::process::exit(0);
    });
    let (mtx, mrx) = mpsc::channel();
    crate::signals::on_exit(midi::release);
    midi::watch(mtx);
    let t = tx.clone();
    thread::spawn(move || {
        while let Ok(e) = mrx.recv() {
            if t.send(Input::Midi(e)).is_err() {
                break;
            }
        }
    });
    let t = tx.clone();
    thread::spawn(move || loop {
        thread::sleep(POS_EVERY);
        if t.send(Input::Tick).is_err() {
            break;
        }
    });

    let mut target: Option<u32> = None;
    let mut drum_target: Option<u32> = None;
    // The track each held key went down on: its key up goes there, though another track was picked meanwhile, or the
    // first track's note would sound on (a synth with a long Length)
    let mut held = Held::new();
    let mut was_playing = false;
    let mut last_peak = Instant::now();
    // A Launchkey's lights (#5298): the pads held, the drum track's notes as they play, play and record
    let mut lights = Lights::default();
    let mut song = lights::Song::default();
    let mut last_beat = 0.0;
    // The output's callbacks watched (health.rs), and one that never opened looked for again now and then
    let mut watchdog = Watchdog::new(Instant::now());
    let mut looked = Instant::now();
    for input in rx {
        match input {
            Input::Line(line) => {
                let Ok(v) = serde_json::from_str::<Value>(&line) else {
                    error(format!("Not JSON: {line}"));
                    continue;
                };
                // The audio thread's numbers (health.rs): how long its callbacks take against their budget
                if v.get("cmd").and_then(Value::as_str) == Some("stats") {
                    let mut ev = json!({"ev": "stats", "sampleRate": sr});
                    if let Ok(o) = &output {
                        merge(&mut ev, o.health.json(o.sample_rate as f32));
                    }
                    emit(ev);
                    continue;
                }
                // The songs' folder, which an audio track's clips are found in (#5318): on any command
                if let Some(dir) = v.get("dir").and_then(Value::as_str) {
                    control.clips.dir = dir.into();
                }
                let cmd = v.get("cmd").and_then(Value::as_str).unwrap_or("");
                let t = tx.clone();
                if let Some(evs) = recorder.handle(cmd, &v, &mut control, move |ev| {
                    let _ = t.send(Input::Done(ev));
                }) {
                    evs.into_iter().for_each(emit);
                    continue;
                }
                handle(&v, &mut control, &mut bank, &tx, &mut target, &mut drum_target, (&mut lights, &mut song));
            }
            Input::Done(v) => emit(v),
            Input::Midi(MidiEvent::Ports(ports)) => emit(json!({"ev": "midiPorts", "ports": ports})),
            Input::Midi(MidiEvent::Msg(port, m)) => {
                // Where the song was when the key went down or up: the window records the note there
                let beat = f64::from_bits(shared.beat.load(Ordering::Relaxed));
                let (cmd, ev) = on_midi(port, m, target, drum_target, &mut held, beat);
                if let Some(cmd) = cmd {
                    control.send(cmd);
                }
                match m {
                    MidiMsg::NoteOn { key, pad: true, .. } => lights.press(key, true),
                    MidiMsg::NoteOff { key, pad: true, .. } => lights.press(key, false),
                    _ => {}
                }
                midi::paint(&lights.surface(Instant::now()));
                emit(ev);
            }
            // A keyboard unplugged with keys down: they go up, as if let go, on the tracks they played, so no note
            // hangs on and a recording ends them (#5317)
            Input::Midi(MidiEvent::Gone(port)) => {
                for m in unplugged(&held, port) {
                    let _ = tx.send(Input::Midi(MidiEvent::Msg(port, m)));
                }
            }
            Input::Tick => {
                // The sound card stopped asking (gone, PipeWire restarted): the engine ends and the window starts it
                // again (app/Engine.qml), which opens the output anew and gets the song back. One that never opened
                // is looked for every few seconds, and the engine started again once it opens (#5317).
                let exporting = EXPORTS.load(Ordering::SeqCst) > 0;
                if let Ok(o) = &output {
                    // Still stalled once the export is done: the next tick after it
                    if watchdog.stalled(o.health.callbacks.load(Ordering::Relaxed), Instant::now()) && !exporting {
                        restart("The sound output stopped: starting the engine again");
                    }
                } else if looked.elapsed() > RETRY && !audio::null_wanted() && !exporting {
                    looked = Instant::now();
                    if audio::available() {
                        restart("A sound output came: starting the engine again with it");
                    }
                }
                // An armed input's level, and its take's length (#5318)
                if let Some(ev) = recorder.tick() {
                    emit(ev);
                }
                let playing = shared.playing.load(Ordering::Relaxed);
                let peak = f32::from_bits(shared.peak.swap(0, Ordering::Relaxed));
                if playing || was_playing || (peak > 0.001 && last_peak.elapsed() > POS_EVERY) {
                    let beat = f64::from_bits(shared.beat.load(Ordering::Relaxed));
                    // Each track's loudest sample since the last, by its id (the window's mixer, #5322)
                    let mut levels = serde_json::Map::new();
                    for m in shared.meters.iter() {
                        let id = m.id.load(Ordering::Relaxed);
                        let p = f32::from_bits(m.peak.swap(0, Ordering::Relaxed));
                        if id != 0 {
                            levels.insert(id.to_string(), json!((p as f64 * 1000.0).round() / 1000.0));
                        }
                    }
                    let counting = shared.counting.load(Ordering::Relaxed);
                    emit(json!({"ev": "pos", "beat": beat, "playing": playing, "counting": counting, "peak": peak,
                                "levels": levels}));
                    last_peak = Instant::now();
                }
                let beat = f64::from_bits(shared.beat.load(Ordering::Relaxed));
                let now = Instant::now();
                lights.playing = playing;
                if playing {
                    // About two ticks of the song: where a play that just started or came round the loop looks back
                    let span = song.tempo.max(1.0) / 60.0 * POS_EVERY.as_secs_f64() * 2.0;
                    let from = if was_playing { last_beat } else { beat - span };
                    for key in
                        drum_target.map(|id| lights::played(song.heard(id), from, beat, span)).unwrap_or_default()
                    {
                        lights.flash(key, now);
                    }
                }
                last_beat = beat;
                midi::paint(&lights.surface(now));
                was_playing = playing;
            }
        }
    }
    drop(output);
}

/// Exports rendering now (`export`, each on a thread of its own): the engine isn't started again under one, which needs
/// no sound card and would be lost, its WAV left half written (#5317)
static EXPORTS: AtomicUsize = AtomicUsize::new(0);

/// The engine ends for the window to start it again (app/Engine.qml restarts one that exits), saying why first
fn restart(why: &str) -> ! {
    error(why);
    midi::release();
    std::process::exit(0)
}

/// The keys down, by input, channel and key: the track each went down on and whether it was a pad
pub(crate) type Held = HashMap<(u32, u8, u8), (Option<u32>, bool)>;

/// The note-offs for the keys an input still holds down, lowest first
fn unplugged(held: &Held, port: u32) -> Vec<MidiMsg> {
    let mut keys: Vec<MidiMsg> = held
        .iter()
        .filter(|((p, _, _), _)| *p == port)
        .map(|(&(_, ch, key), &(_, pad))| MidiMsg::NoteOff { ch, key, pad })
        .collect();
    keys.sort_by_key(|m| match m {
        MidiMsg::NoteOff { ch, key, .. } => (*ch, *key),
        _ => (0, 0),
    });
    keys
}

/// A MIDI message's note for the engine, straight for no delay, and its event for the window, which records the notes
/// while recording, turns the picked track's knobs and acts on a control surface's buttons (Recorder.qml)
pub(crate) fn on_midi(
    port: u32,
    m: MidiMsg,
    target: Option<u32>,
    drum_target: Option<u32>,
    held: &mut Held,
    beat: f64,
) -> (Option<Cmd>, Value) {
    let to = |pad: bool| route(pad, target, drum_target);
    match m {
        MidiMsg::NoteOn { ch, key, vel, pad } => {
            held.insert((port, ch, key), (to(pad), pad));
            (
                to(pad).map(|track| Cmd::NoteOn { track, key, vel, secs: None }),
                json!({"ev": "midi", "type": "on", "ch": ch, "key": key, "vel": vel, "track": to(pad), "beat": beat}),
            )
        }
        MidiMsg::NoteOff { ch, key, pad } => {
            let to = key_up(held, port, ch, key, to(pad));
            (
                to.map(|track| Cmd::NoteOff { track, key }),
                json!({"ev": "midi", "type": "off", "ch": ch, "key": key, "track": to, "beat": beat}),
            )
        }
        MidiMsg::Cc { ch, cc, value, knob } => {
            // A mod wheel (CC 1 where it isn't one of the keyboard's knobs) goes to the track the keys play (#5364)
            let wheel = (cc == MOD_WHEEL && knob.is_none())
                .then(|| to(false).map(|track| Cmd::Wheel { track, value: value as f32 / 127.0 }))
                .flatten();
            (wheel, json!({"ev": "midi", "type": "cc", "ch": ch, "cc": cc, "value": value, "knob": knob}))
        }
        // The pitch wheel bends the track the keys play, not the pads' drums (#5372)
        MidiMsg::Bend { ch, value } => (
            to(false).map(|track| Cmd::Bend { track, semis: midi::bend_semis(value) }),
            json!({"ev": "midi", "type": "bend", "ch": ch, "value": value, "track": to(false)}),
        ),
        MidiMsg::Mix { ch, cc, value, knob } => {
            (None, json!({"ev": "midi", "type": "mix", "ch": ch, "cc": cc, "value": value, "knob": knob}))
        }
        MidiMsg::Button(b) => (None, json!({"ev": "midi", "type": "button", "button": b.name()})),
    }
}

const MOD_WHEEL: u8 = 1;

/// The track a MIDI note plays: a pad (midi::parse) the first drum track, any key on any channel the picked track
fn route(pad: bool, target: Option<u32>, drum_target: Option<u32>) -> Option<u32> {
    if pad {
        drum_target.or(target)
    } else {
        target
    }
}

/// Where a key going up sends its note-off: the track it went down on (held), else where it would play now
fn key_up(held: &mut Held, port: u32, ch: u8, key: u8, now: Option<u32>) -> Option<u32> {
    held.remove(&(port, ch, key)).map(|(track, _)| track).unwrap_or(now)
}

/// What the window shows of the SoundFont: its name and file (null without one), the kits (its recorded ones only with
/// it) and its 128 programs' names (none without it)
fn bank_info(bank: &Option<Arc<SoundBank>>) -> Value {
    let kits: Vec<Value> = drums::KITS
        .iter()
        .filter(|(id, _)| bank.is_some() || drums::sampled_kit(id).is_none())
        .map(|(id, name)| json!({"id": id, "name": name}))
        .collect();
    json!({
        "soundfont": bank.as_ref().map(|b| b.name.clone()),
        "soundfontPath": bank.as_ref().map(|b| b.path.to_string_lossy().into_owned()),
        "soundfontOwn": bank.as_ref().is_some_and(|b| b.own),
        "kits": kits,
        "programs": if bank.is_some() { json!(GM_NAMES.to_vec()) } else { json!([]) },
    })
}

fn merge(into: &mut Value, from: Value) {
    if let (Some(a), Value::Object(b)) = (into.as_object_mut(), from) {
        a.extend(b);
    }
}

fn handle(
    v: &Value,
    control: &mut Control,
    bank: &mut Option<Arc<SoundBank>>,
    tx: &mpsc::Sender<Input>,
    target: &mut Option<u32>,
    drum_target: &mut Option<u32>,
    (lights, song): (&mut Lights, &mut lights::Song),
) {
    let num = |k: &str| v.get(k).and_then(Value::as_f64);
    let id = |k: &str| v.get(k).and_then(Value::as_u64).map(|n| n as u32);
    let byte = |k: &str, d: u8| v.get(k).and_then(Value::as_u64).map(|n| n.min(127) as u8).unwrap_or(d);
    let path = v.get("path").and_then(Value::as_str).unwrap_or("").to_string();
    match v.get("cmd").and_then(Value::as_str).unwrap_or("") {
        "project" => match serde_json::from_value::<Project>(v["project"].clone()) {
            Ok(p) => {
                control.set_project(&p);
                song.set_project(&p);
            }
            Err(e) => error(format!("Bad project: {e}")),
        },
        // Without `notes` (a knob's step, #5324): the track keeps the notes it has, a lighter message
        "track" => match serde_json::from_value::<Track>(v["track"].clone()) {
            Ok(t) => {
                let keep = v["track"].get("notes").is_none();
                control.set_track(&t, keep);
                if keep {
                    song.set_mix(&t);
                } else {
                    song.set_track(&t);
                }
            }
            Err(e) => error(format!("Bad track: {e}")),
        },
        // Looked for again (a SoundFont downloaded into Studio's folder): the window sends the project after `soundfont`,
        // which builds every track's instrument anew with it. The old one is dropped as its instruments come back.
        "soundfont" => {
            *bank = SoundBank::find().map(Arc::new);
            control.set_bank(bank.clone());
            let mut ev = json!({"ev": "soundfont"});
            merge(&mut ev, bank_info(bank));
            emit(ev);
        }
        // With countIn (beats, #5378) recording's count-in: the song from that far before `from`, clicking up to it
        "play" => {
            let from = num("from").unwrap_or(0.0);
            match num("countIn").filter(|c| *c > 0.0) {
                Some(c) => control.send(Cmd::CountIn { from: from - c, to: from }),
                None => control.send(Cmd::Play(from)),
            }
        }
        "stop" => control.send(Cmd::Stop),
        "locate" => control.send(Cmd::Locate(num("beat").unwrap_or(0.0))),
        "noteOn" => {
            if let Some(track) = id("track") {
                let secs = num("secs").map(|s| s as f32);
                control.send(Cmd::NoteOn { track, key: byte("key", 60), vel: byte("vel", 100), secs });
            }
        }
        // The metronome (#5300): on or off, and its volume 0–1. The live engine's only: an export never clicks.
        "metronome" => {
            let on = v.get("on").and_then(Value::as_bool).unwrap_or(false);
            control.send(Cmd::Metronome { on, volume: num("volume").unwrap_or(0.6) as f32 });
        }
        "noteOff" => {
            if let Some(track) = id("track") {
                control.send(Cmd::NoteOff { track, key: byte("key", 60) });
            }
        }
        // What a Launchkey's lights show that only the window knows: the theme's accent and whether it is recording
        "surface" => {
            if let Some(rgb) = v.get("accent").and_then(Value::as_str).and_then(lights::parse_hex) {
                lights.set_accent(rgb);
            }
            lights.recording = v.get("recording").and_then(Value::as_bool).unwrap_or(false);
        }
        "midiTarget" => {
            // The mod and pitch wheels are the keys' (#5364, #5372): the track they leave lets them go, or its notes
            // would keep a vibrato or a bend nothing on screen shows
            let next = id("track");
            if let Some(old) = target.filter(|&t| Some(t) != next) {
                control.send(Cmd::Wheel { track: old, value: 0.0 });
                control.send(Cmd::Bend { track: old, semis: 0.0 });
            }
            *target = next;
            *drum_target = id("drums");
        }
        "save" => match serde_json::from_value::<Project>(v["project"].clone()) {
            Ok(p) => match save(&path, &p) {
                Ok(()) => emit(json!({"ev": "saved", "path": path})),
                Err(e) => error(format!("Couldn't save {path}: {e}")),
            },
            Err(e) => error(format!("Bad project: {e}")),
        },
        "load" => match std::fs::read_to_string(&path)
            .map_err(|e| e.to_string())
            .and_then(|s| serde_json::from_str::<Project>(&s).map_err(|e| e.to_string()))
        {
            Ok(p) => emit(json!({"ev": "loaded", "path": path, "project": p})),
            Err(e) => error(format!("Couldn't open {path}: {e}")),
        },
        "export" => match serde_json::from_value::<Project>(v["project"].clone()) {
            Ok(p) => {
                // Rendered beside the live engine, on a thread of its own, so the window and the sound go on
                let (bank, tx) = (bank.clone(), tx.clone());
                let dir = control.clips.dir.clone();
                EXPORTS.fetch_add(1, Ordering::SeqCst);
                thread::spawn(move || {
                    let samples = render::render_in(&p, bank, Some(&dir));
                    let ev = match render::write_wav(&path, &samples) {
                        Ok(()) => json!({"ev": "exported", "path": path}),
                        Err(e) => json!({"ev": "error", "message": format!("Couldn't export {path}: {e}")}),
                    };
                    EXPORTS.fetch_sub(1, Ordering::SeqCst);
                    let _ = tx.send(Input::Done(ev));
                });
            }
            Err(e) => error(format!("Bad project: {e}")),
        },
        "songs" => emit(json!({"ev": "songs", "songs": songs(&path)})),
        // The first song a new user finds: the demo, saved where asked and opened
        "demo" => {
            let p = demo::song();
            match save(&path, &p) {
                Ok(()) => emit(json!({"ev": "loaded", "path": path, "project": p})),
                Err(e) => error(format!("Couldn't save {path}: {e}")),
            }
        }
        "quit" => {
            midi::release();
            std::process::exit(0)
        }
        other => error(format!("Unknown command: {other}")),
    }
}

/// Written beside and moved over, so a crash mid-save never leaves half a song
pub fn save(path: &str, p: &Project) -> std::io::Result<()> {
    if let Some(dir) = std::path::Path::new(path).parent() {
        std::fs::create_dir_all(dir)?;
    }
    let tmp = format!("{path}.part");
    std::fs::write(&tmp, serde_json::to_string_pretty(p)?)?;
    std::fs::rename(tmp, path)
}

/// The .studio files in a folder, newest first: { path, name, modified (Unix seconds) }
fn songs(dir: &str) -> Vec<Value> {
    let Ok(entries) = std::fs::read_dir(dir) else { return Vec::new() };
    let mut list: Vec<(u64, Value)> = entries
        .flatten()
        .filter(|e| e.path().extension().is_some_and(|x| x == "studio"))
        .map(|e| {
            let modified = e
                .metadata()
                .and_then(|m| m.modified())
                .ok()
                .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                .map(|d| d.as_secs())
                .unwrap_or(0);
            let p = e.path();
            let name = p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
            (modified, json!({"path": p.to_string_lossy(), "name": name, "modified": modified}))
        })
        .collect();
    list.sort_by_key(|e| std::cmp::Reverse(e.0));
    list.into_iter().map(|(_, v)| v).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    // What a note from each input plays, with track 2 picked and track 1 the first drum track (#5283)
    fn plays(port: &str, ch: u8) -> Option<u32> {
        match midi::parse(&[0x90 | ch, 60, 100], midi::has_pads(port), false) {
            Some(MidiMsg::NoteOn { pad, .. }) => route(pad, Some(2), Some(1)),
            _ => None,
        }
    }

    #[test]
    fn a_keyboard_plays_the_picked_track_on_any_channel() {
        let lpk = "LPK25 mk2:LPK25 mk2 MIDI 1 24:0";
        // Channel 1, a preset's channel (4) and General MIDI's drum channel 10: all the picked track
        for ch in [0, 3, 9] {
            assert_eq!(plays(lpk, ch), Some(2), "channel {}", ch + 1);
        }
    }

    #[test]
    fn a_key_held_across_a_pick_lets_go_of_the_track_it_played() {
        let mut held = Held::new();
        held.insert((0, 0, 60), (Some(2), false));
        // Track 3 picked while the key is down: the note-off still goes to 2, and only once
        assert_eq!(key_up(&mut held, 0, 0, 60, Some(3)), Some(2));
        assert_eq!(key_up(&mut held, 0, 0, 60, Some(3)), Some(3));
    }

    // A Launchkey MK3 in DAW mode (#5288), as the device sends them: Play, a knob and a pad reach the window's play,
    // the picked track's knob and the drum track
    #[test]
    fn a_launchkeys_play_knob_and_pad() {
        let mut lk = crate::launchkey::DawPort::default();
        let mut held = Held::new();
        let mut feed = |bytes: &[u8]| {
            let m = lk.parse(bytes).expect("a message Studio uses");
            on_midi(0, m, Some(2), Some(1), &mut held, 4.0)
        };
        let (cmd, ev) = feed(&[0xbf, 115, 127]);
        assert!(cmd.is_none());
        assert_eq!(ev, json!({"ev": "midi", "type": "button", "button": "play"}));
        let (_, ev) = feed(&[0xbf, 116, 127]);
        assert_eq!(ev["button"], "stop");
        let (_, ev) = feed(&[0xbf, 23, 100]);
        assert_eq!((ev["type"].as_str(), ev["knob"].as_u64(), ev["value"].as_u64()), (Some("cc"), Some(2), Some(100)));
        // A Session pad on the DAW port: the drum track, not the picked one
        let (cmd, ev) = feed(&[0x90, 112, 90]);
        assert!(matches!(cmd, Some(Cmd::NoteOn { track: 1, key: 36, vel: 90, .. })));
        assert_eq!(ev["track"], 1);
        let (cmd, _) = feed(&[0x90, 112, 0]);
        assert!(matches!(cmd, Some(Cmd::NoteOff { track: 1, key: 36 })));
        // A Drum-layout pad (the layout Studio picks), also on the DAW port
        let (cmd, _) = feed(&[0x99, 40, 112]);
        assert!(matches!(cmd, Some(Cmd::NoteOn { track: 1, key: 40, vel: 112, .. })));
        // A pad on the keys' port (standalone mode), as any pad device's
        let keys = "Launchkey MK3 25:Launchkey MK3 25 LKMK3 MIDI In 24:0";
        assert_eq!(plays(keys, 9), Some(1));
        assert_eq!(plays(keys, 0), Some(2));
    }

    // A keyboard unplugged with keys down (#5317): their note-offs go to the tracks they played, though another is
    // picked by then, and only that keyboard's; another's held key plays on
    #[test]
    fn an_unplugged_keyboards_held_keys_go_up() {
        let mut held = Held::new();
        let on = |key, pad| MidiMsg::NoteOn { ch: 0, key, vel: 100, pad };
        on_midi(1, on(60, false), Some(2), Some(5), &mut held, 0.0);
        on_midi(1, on(36, true), Some(2), Some(5), &mut held, 0.0);
        on_midi(1, on(64, false), Some(2), Some(5), &mut held, 0.0);
        on_midi(1, MidiMsg::NoteOff { ch: 0, key: 64, pad: false }, Some(2), Some(5), &mut held, 0.0);
        on_midi(7, on(67, false), Some(2), Some(5), &mut held, 0.0);
        let offs = unplugged(&held, 1);
        assert_eq!(offs.len(), 2, "the two keys still down on input 1");
        let sent: Vec<_> = offs
            .into_iter()
            .map(|m| match on_midi(1, m, Some(3), None, &mut held, 1.0) {
                (Some(Cmd::NoteOff { track, key }), ev) => (track, key, ev["type"].as_str().map(String::from)),
                _ => panic!("a note-off"),
            })
            .collect();
        assert_eq!(sent, vec![(5, 36, Some("off".into())), (2, 60, Some("off".into()))]);
        assert!(unplugged(&held, 1).is_empty());
        assert_eq!(unplugged(&held, 7).len(), 1, "the other keyboard's key is still down");
    }

    #[test]
    fn an_mpk_minis_pads_play_the_drum_track() {
        let mpk = "MPK mini 3:MPK mini 3 MIDI 1 20:0";
        assert_eq!(plays(mpk, 9), Some(1));
        assert_eq!(plays(mpk, 0), Some(2));
        // No drum track: the pads play the picked one
        assert_eq!(route(true, Some(2), None), Some(2));
    }
}
