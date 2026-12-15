// The control side of the engine: turns a project (as the window sends it) into Cmd messages for the audio thread,
// building an instrument only for a track that is new or whose kind, kit or program changed. Building one (a
// SoundFont player allocates) happens here, never on the audio thread.
use crate::engine::{Cmd, Global, TrackMix};
use crate::instrument;
use crate::project::{Project, Track};
use crate::sampled::SoundBank;
use std::collections::HashMap;
use std::sync::mpsc::Sender;
use std::sync::Arc;

pub struct Control {
    tx: Sender<Cmd>,
    sr: f32,
    bank: Option<Arc<SoundBank>>,
    /// The instrument each track id has on the audio side, by Track::instrument_key
    keys: HashMap<u32, String>,
}

pub fn mix_of(t: &Track) -> TrackMix {
    let mut notes = t.notes.clone();
    notes.sort_by(|a, b| a.t.total_cmp(&b.t));
    TrackMix {
        id: t.id,
        volume: t.volume,
        pan: t.pan,
        reverb: t.reverb.clamp(0.0, 1.0),
        delay: t.delay.clamp(0.0, 1.0),
        mute: t.mute,
        solo: t.solo,
        synth: t.synth.clone(),
        notes,
    }
}

pub fn global_of(p: &Project) -> Global {
    let (loop_start, loop_end) = p.loop_range();
    Global { tempo: p.tempo, loop_start, loop_end, reverb: p.reverb.clone(), delay: p.delay.clone() }
}

impl Control {
    pub fn new(tx: Sender<Cmd>, sr: f32, bank: Option<Arc<SoundBank>>) -> Self {
        Control { tx, sr, bank, keys: HashMap::new() }
    }

    pub fn send(&self, cmd: Cmd) {
        let _ = self.tx.send(cmd);
    }

    fn instrument_for(&mut self, t: &Track) -> Option<Box<dyn instrument::Instrument>> {
        let key = t.instrument_key();
        if self.keys.get(&t.id) == Some(&key) {
            return None;
        }
        self.keys.insert(t.id, key);
        Some(instrument::build(t, self.sr, self.bank.as_deref()))
    }

    pub fn set_project(&mut self, p: &Project) {
        self.send(Cmd::Global(Box::new(global_of(p))));
        self.keys.retain(|id, _| p.tracks.iter().any(|t| t.id == *id));
        let list = p.tracks.iter().map(|t| (mix_of(t), self.instrument_for(t))).collect();
        self.send(Cmd::Tracks(list));
    }

    pub fn set_track(&mut self, t: &Track) {
        if !self.keys.contains_key(&t.id) {
            return;
        }
        let inst = self.instrument_for(t);
        self.send(Cmd::Track(Box::new(mix_of(t)), inst));
    }
}
