// MIDI keyboards and pads (an Akai MPK Mini, say): every input there is, connected as it appears and dropped as it
// goes, its messages handed on as MidiMsg. Plugged in while Studio runs, a keyboard works within a couple of seconds.
use midir::{Ignore, MidiInput, MidiInputConnection};
use std::collections::HashMap;
use std::sync::mpsc::Sender;
use std::thread;
use std::time::Duration;

const RESCAN: Duration = Duration::from_secs(2);
/// General MIDI's drum channel (10, counted from 0): where an MPK Mini's pads play
const PAD_CHANNEL: u8 = 9;
/// Inputs whose channel 10 is their pads, by a word in the port's name: Akai's MPK and MPD, Novation's Launchkey,
/// Arturia's MiniLab, Korg's nanoPAD. Any other keyboard's channel is only a setting of its own (an LPK25's presets
/// pick one), so channel 10 there is keys like any other and plays the picked track (#5283).
const PAD_DEVICES: [&str; 6] = ["MPK", "MPD", "Launchkey", "MiniLab", "nanoPAD", "LPD"];

#[derive(Debug, Clone, Copy)]
pub enum MidiMsg {
    /// channel 0–15; `pad`: a pad of a device that has them (its channel 10), else a key
    NoteOn {
        ch: u8,
        key: u8,
        vel: u8,
        pad: bool,
    },
    NoteOff {
        ch: u8,
        key: u8,
        pad: bool,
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

pub fn has_pads(port: &str) -> bool {
    PAD_DEVICES.iter().any(|w| port.to_lowercase().contains(&w.to_lowercase()))
}

/// A message from an input; `pads`: whether that input has pads (has_pads). Program changes, pitch bend and the rest
/// are left out: a keyboard's preset button sends a program change, and it mustn't change the track's sound.
pub fn parse(bytes: &[u8], pads: bool) -> Option<MidiMsg> {
    let (&status, rest) = bytes.split_first()?;
    let ch = status & 0x0f;
    let pad = pads && ch == PAD_CHANNEL;
    match (status & 0xf0, rest) {
        (0x90, [key, 0, ..]) => Some(MidiMsg::NoteOff { ch, key: *key, pad }),
        (0x90, [key, vel, ..]) => Some(MidiMsg::NoteOn { ch, key: *key, vel: *vel, pad }),
        (0x80, [key, ..]) => Some(MidiMsg::NoteOff { ch, key: *key, pad }),
        (0xb0, [cc, value, ..]) => Some(MidiMsg::Cc { ch, cc: *cc, value: *value }),
        _ => None,
    }
}

/// Runs for the life of the engine. Without ALSA's sequencer (a container, say) it gives up quietly: Studio works
/// without a keyboard.
pub fn watch(tx: Sender<MidiEvent>) {
    thread::spawn(move || {
        let mut connections: HashMap<String, MidiInputConnection<()>> = HashMap::new();
        loop {
            let Ok(probe) = MidiInput::new("nightstudio-probe") else { return };
            let ports = probe.ports();
            let names: Vec<(String, usize)> = ports
                .iter()
                .enumerate()
                .filter_map(|(i, p)| probe.port_name(p).ok().map(|n| (n, i)))
                // The system's loopback and Studio's own ports aren't instruments
                .filter(|(n, _)| !n.contains("Midi Through") && !n.starts_with("nightstudio"))
                .collect();
            let before = connections.len();
            connections.retain(|name, _| names.iter().any(|(n, _)| n == name));
            let mut changed = before != connections.len();
            for (name, i) in &names {
                if connections.contains_key(name) {
                    continue;
                }
                let Ok(mut input) = MidiInput::new("nightstudio") else { continue };
                input.ignore(Ignore::All);
                let Some(port) = input.ports().get(*i).cloned() else { continue };
                let tx = tx.clone();
                let pads = has_pads(name);
                let conn = input.connect(
                    &port,
                    "nightstudio-in",
                    move |_, bytes, _| {
                        if let Some(m) = parse(bytes, pads) {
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pads_only_on_a_device_that_has_them() {
        assert!(has_pads("MPK mini 3:MPK mini 3 MIDI 1 20:0"));
        assert!(!has_pads("LPK25 mk2:LPK25 mk2 MIDI 1 24:0"));
        let on = |ch: u8, pads| parse(&[0x90 | ch, 60, 100], pads);
        assert!(matches!(on(9, true), Some(MidiMsg::NoteOn { pad: true, .. })));
        for ch in [0, 1, 9, 15] {
            assert!(matches!(on(ch, false), Some(MidiMsg::NoteOn { pad: false, key: 60, vel: 100, .. })));
        }
        assert!(matches!(parse(&[0x99, 60, 0], true), Some(MidiMsg::NoteOff { pad: true, .. })));
    }

    #[test]
    fn program_change_is_left_out() {
        assert!(parse(&[0xc0, 5], false).is_none());
        assert!(parse(&[0xc9, 5], true).is_none());
    }
}
