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
        sound: t.sound.clone(),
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

    /// Never waits: a queue full means the audio thread has stalled (no sound card, a long xrun), and the command is
    /// lost. False then.
    fn offer(&self, cmd: Cmd) -> bool {
        self.sweep();
        match self.tx.try_send(cmd) {
            Err(TrySendError::Full(_)) => {
                eprintln!("nightstudio-engine: the audio thread isn't reading its commands");
                false
            }
            _ => true,
        }
    }

    pub fn send(&self, cmd: Cmd) {
        self.offer(cmd);
    }

    /// A lost Tracks or Track command leaves keys saying the engine has instruments it may not: forgotten, the next
    /// project builds them all again (an id the engine has is replaced whole), so no track stays silent
    fn send_tracks(&mut self, cmd: Cmd) {
        if !self.offer(cmd) {
            self.keys.clear();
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
        self.send_tracks(Cmd::Tracks { list, room });
    }

    pub fn set_track(&mut self, t: &Track) {
        if !self.keys.contains_key(&t.id) {
            return;
        }
        // Set up here, as Track::new does for a new track
        let inst = self.instrument_for(t).map(|mut i| {
            i.set_synth(&t.synth);
            i.set_sound(&t.sound);
            i
        });
        self.send_tracks(Cmd::Track(Box::new(mix_of(t)), inst));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine::{self, Engine, Shared};

    #[test]
    fn a_track_lost_to_a_full_queue_comes_back_with_the_next_project() {
        let (ce, ee) = engine::link();
        let mut engine = Engine::new(48000.0, ee, Arc::new(Shared::default()));
        let mut control = Control::new(ce, 48000.0, None);
        let one = Project { tracks: vec![Track { id: 1, ..Track::default() }], ..Project::default() };
        // The audio thread stalls: the queue fills, and the project with track 9 is lost
        while control.offer(Cmd::Stop) {}
        let mut two = one.clone();
        two.tracks.push(Track { id: 9, ..Track::default() });
        control.set_project(&two);
        let (mut l, mut r) = (vec![0f32; 64], vec![0f32; 64]);
        engine.render(&mut l, &mut r);
        control.set_project(&two);
        engine.render(&mut l, &mut r);
        assert_eq!(engine.track_ids(), vec![1, 9]);
    }
}
