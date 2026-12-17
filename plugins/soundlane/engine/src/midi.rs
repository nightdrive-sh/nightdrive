// MIDI keyboards and pads (an Akai MPK Mini, say): every input there is, connected as it appears and dropped as it
// goes, its messages handed on as MidiMsg. Plugged in while Soundlane runs, a keyboard works within a couple of seconds.
use midir::{Ignore, MidiInput, MidiInputConnection};
use std::collections::HashMap;
use std::sync::mpsc::Sender;
use std::thread;
use std::time::Duration;

const RESCAN: Duration = Duration::from_secs(2);

#[derive(Debug, Clone, Copy)]
pub enum MidiMsg {
    /// channel 0–15 (an MPK Mini's pads play on 9, General MIDI's drum channel)
    NoteOn {
        ch: u8,
        key: u8,
        vel: u8,
    },
    NoteOff {
        ch: u8,
        key: u8,
    },
    Cc {
        ch: u8,
        cc: u8,
        value: u8,
    },
}

pub enum MidiEvent {
    Msg(MidiMsg),
    Ports(Vec<String>),
}

fn parse(bytes: &[u8]) -> Option<MidiMsg> {
    let (&status, rest) = bytes.split_first()?;
    let ch = status & 0x0f;
    match (status & 0xf0, rest) {
        (0x90, [key, 0, ..]) => Some(MidiMsg::NoteOff { ch, key: *key }),
        (0x90, [key, vel, ..]) => Some(MidiMsg::NoteOn { ch, key: *key, vel: *vel }),
        (0x80, [key, ..]) => Some(MidiMsg::NoteOff { ch, key: *key }),
        (0xb0, [cc, value, ..]) => Some(MidiMsg::Cc { ch, cc: *cc, value: *value }),
        _ => None,
    }
}

/// Runs for the life of the engine. Without ALSA's sequencer (a container, say) it gives up quietly: Soundlane works
/// without a keyboard.
pub fn watch(tx: Sender<MidiEvent>) {
    thread::spawn(move || {
        let mut connections: HashMap<String, MidiInputConnection<()>> = HashMap::new();
        loop {
            let Ok(probe) = MidiInput::new("soundlane-probe") else { return };
            let ports = probe.ports();
            let names: Vec<(String, usize)> = ports
                .iter()
                .enumerate()
                .filter_map(|(i, p)| probe.port_name(p).ok().map(|n| (n, i)))
                // The system's loopback and Soundlane's own ports aren't instruments
                .filter(|(n, _)| !n.contains("Midi Through") && !n.starts_with("soundlane"))
                .collect();
            let before = connections.len();
            connections.retain(|name, _| names.iter().any(|(n, _)| n == name));
            let mut changed = before != connections.len();
            for (name, i) in &names {
                if connections.contains_key(name) {
                    continue;
                }
                let Ok(mut input) = MidiInput::new("soundlane") else { continue };
                input.ignore(Ignore::All);
                let Some(port) = input.ports().get(*i).cloned() else { continue };
                let tx = tx.clone();
                let conn = input.connect(
                    &port,
                    "soundlane-in",
                    move |_, bytes, _| {
                        if let Some(m) = parse(bytes) {
                            let _ = tx.send(MidiEvent::Msg(m));
                        }
                    },
                    (),
                );
                if let Ok(c) = conn {
                    connections.insert(name.clone(), c);
                    changed = true;
                }
            }
            if changed {
                let mut list: Vec<String> = connections.keys().cloned().collect();
                list.sort();
                if tx.send(MidiEvent::Ports(list)).is_err() {
                    return;
                }
            }
            thread::sleep(RESCAN);
        }
    });
}
