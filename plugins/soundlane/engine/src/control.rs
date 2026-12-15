// The control side of the engine: turns a project (as the window sends it) into Cmd messages for the audio thread,
// building an instrument only for a track that is new or whose kind, kit or program changed. Building one (a
// SoundFont player allocates) happens here, never on the audio thread, and so does dropping what it replaced (Trash).
use crate::engine::{Cmd, ControlEnds, Global, Incoming, TrackMix, Trash};
use crate::instrument;
use crate::project::{Project, Track};
use crate::sampled::SoundBank;
use std::collections::HashMap;
use std::sync::mpsc::{Receiver, SyncSender, TrySendError};
use std::sync::Arc;

pub struct Control {
    tx: SyncSender<Cmd>,
    trash: Receiver<Trash>,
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
    pub fn new(ends: ControlEnds, sr: f32, bank: Option<Arc<SoundBank>>) -> Self {
        Control { tx: ends.tx, trash: ends.trash, sr, bank, keys: HashMap::new() }
    }

    /// Drops what the audio thread gave back
    pub fn sweep(&self) {
        while self.trash.try_recv().is_ok() {}
    }

    /// Never waits: a queue full means the audio thread has stopped (no sound card), and a command for it is lost anyway
    pub fn send(&self, cmd: Cmd) {
        self.sweep();
        if let Err(TrySendError::Full(_)) = self.tx.try_send(cmd) {
            eprintln!("soundlane-engine: the audio thread isn't reading its commands");
        }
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
        let list: Vec<Incoming> = p
            .tracks
            .iter()
            .map(|t| match self.instrument_for(t) {
                Some(inst) => Incoming::New(crate::engine::Track::new(mix_of(t), inst)),
                None => Incoming::Keep(mix_of(t)),
            })
            .collect();
        let room = Vec::with_capacity(list.len());
        self.send(Cmd::Tracks { list, room });
    }

    pub fn set_track(&mut self, t: &Track) {
        if !self.keys.contains_key(&t.id) {
            return;
        }
        // Set up here, as Track::new does for a new track
        let inst = self.instrument_for(t).map(|mut i| {
            i.set_synth(&t.synth);
            i
        });
        self.send(Cmd::Track(Box::new(mix_of(t)), inst));
    }
}
