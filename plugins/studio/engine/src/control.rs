// The control side of the engine: turns a project (as the window sends it) into Cmd messages for the audio thread,
// building an instrument only for a track that is new or whose kind, kit or program changed. Building one (a
// SoundFont player allocates) happens here, never on the audio thread, and so does dropping what it replaced (Trash).
use crate::clips::ClipCache;
use crate::engine::{Cmd, ControlEnds, Global, Incoming, MasterMix, TrackMix, Trash};
use crate::fx_chain::{self, FxChain};
use crate::instrument;
use crate::note_fx;
use crate::pieces::Pieces;
use crate::project::{Effect, Project, Track};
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
    /// The shape of each track's effect chain on the audio side (fx_chain::shape_key)
    chains: HashMap<u32, String>,
    /// The shape of each track's note-effect groups on the audio side (note_fx::shape_key)
    groups: HashMap<u32, String>,
    /// The shape of the master's chain on the audio side (#5382); None until one is sent, or after one was lost
    master: Option<String>,
    /// The song's tempo, which a new Delay is set for
    tempo: f64,
    /// The audio tracks' recorded files (#5318)
    pub clips: ClipCache,
}

pub fn mix_of(t: &Track) -> TrackMix {
    let mut notes = t.notes.clone();
    notes.sort_by(|a, b| a.t.total_cmp(&b.t));
    TrackMix {
        id: t.id,
        volume: t.volume,
        pan: t.pan,
        mute: t.mute,
        solo: t.solo,
        synth: t.synth.clone(),
        sound: t.sound.clone(),
        fm: t.fm.clone(),
        pieces: Pieces::of(t),
        notes,
        effects: fx_chain::settings_of(&t.effects),
        chain: None,
        clips: Vec::new(),
        keep_notes: false,
        groups: note_fx::settings_of(t),
        new_groups: None,
    }
}

pub fn global_of(p: &Project) -> Global {
    let (loop_start, loop_end) = p.loop_range();
    Global {
        tempo: p.tempo,
        beats_per_bar: p.beats_per_bar,
        loop_start,
        loop_end,
    }
}

impl Control {
    pub fn new(ends: ControlEnds, sr: f32, bank: Option<Arc<SoundBank>>) -> Self {
        Control {
            tx: ends.tx,
            trash: ends.trash,
            sr,
            bank,
            keys: HashMap::new(),
            chains: HashMap::new(),
            groups: HashMap::new(),
            master: None,
            tempo: 110.0,
            clips: ClipCache::default(),
        }
    }

    /// A SoundFont downloaded or put in Studio's folder: every track's instrument is built again with it when the
    /// window sends the project next (keys forgotten), so a song plays on at once with the new sounds
    pub fn set_bank(&mut self, bank: Option<Arc<SoundBank>>) {
        self.bank = bank;
        self.keys.clear();
        self.groups.clear();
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
            self.chains.clear();
            self.groups.clear();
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

    /// A new chain for a track whose effects changed shape (or for a new track, `always`); None keeps the one it has
    fn chain_for(&mut self, id: u32, mix: &TrackMix, always: bool) -> Option<Box<FxChain>> {
        let key = fx_chain::shape_key(&mix.effects);
        if !always && self.chains.get(&id) == Some(&key) {
            return None;
        }
        // Room for the old chain's effects to fade out in (FxChain::adopt), counted from its shape
        let room = self.chains.get(&id).map_or(0, |k| if k.is_empty() { 0 } else { k.split(',').count() });
        self.chains.insert(id, key);
        Some(Box::new(FxChain::with_room(&mix.effects, self.sr, self.tempo, room)))
    }

    /// New note-effect groups for a track whose groups changed shape, or whose instrument is new (`new_inst`, which
    /// builds them again of its kind); None keeps the ones it has
    fn groups_for(&mut self, t: &Track, mix: &crate::engine::TrackMix, new_inst: bool) -> Option<Box<note_fx::NewGroups>> {
        let key = note_fx::shape_key(t, &mix.groups);
        let had = self.groups.get(&t.id);
        if !new_inst && had == Some(&key) {
            return None;
        }
        // Room for the old chains' effects to fade out in: the most any had
        let room = had.map_or(0, |k| k.split(';').map(|g| g.split(',').filter(|s| !s.ends_with(':')).count()).max().unwrap_or(0));
        self.groups.insert(t.id, key);
        let list = note_fx::build(t, &mix.groups, self.sr, self.tempo, self.bank.as_deref(), room);
        Some(Box::new(note_fx::NewGroups { list, keep_inst: !new_inst }))
    }

    /// The master's effects (#5382): a new chain only when their shape changed, as a track's (chain_for); a knob's
    /// step only sets the one the engine has
    pub fn set_master(&mut self, effects: &[Effect]) {
        let settings = fx_chain::settings_of(effects);
        let key = fx_chain::shape_key(&settings);
        let chain = if self.master.as_ref() == Some(&key) {
            None
        } else {
            let room = self.master.as_ref().map_or(0, |k| if k.is_empty() { 0 } else { k.split(',').count() });
            Some(Box::new(FxChain::with_room(&settings, self.sr, self.tempo, room)))
        };
        let sent = self.offer(Cmd::Master(Box::new(MasterMix { effects: settings, chain })));
        // Lost: the next one builds the chain again, whatever the engine has
        self.master = if sent { Some(key) } else { None };
    }

    /// A track's mix with its clips' files read (an audio track's), at the song's tempo
    fn mix_with_clips(&mut self, t: &Track) -> TrackMix {
        let mut mix = mix_of(t);
        if !t.clips.is_empty() {
            let bps = self.tempo.clamp(crate::engine::TEMPO_MIN, crate::engine::TEMPO_MAX) / 60.0;
            mix.clips = self.clips.plays(&t.clips, bps);
        }
        mix
    }

    pub fn set_project(&mut self, p: &Project) {
        self.send(Cmd::Global(Box::new(global_of(p))));
        self.tempo = p.tempo;
        self.set_master(&p.effects);
        self.clips.keep_only(p.tracks.iter().flat_map(|t| t.clips.iter()));
        self.keys.retain(|id, _| p.tracks.iter().any(|t| t.id == *id));
        self.chains.retain(|id, _| p.tracks.iter().any(|t| t.id == *id));
        self.groups.retain(|id, _| p.tracks.iter().any(|t| t.id == *id));
        let list: Vec<Incoming> = p
            .tracks
            .iter()
            .map(|t| {
                let mut mix = self.mix_with_clips(t);
                match self.instrument_for(t) {
                    Some(inst) => {
                        // A new track object: its chain is built with it
                        mix.chain = self.chain_for(t.id, &mix, true);
                        mix.new_groups = self.groups_for(t, &mix, true);
                        Incoming::New(crate::engine::Track::new(mix, inst))
                    }
                    None => {
                        mix.chain = self.chain_for(t.id, &mix, false);
                        mix.new_groups = self.groups_for(t, &mix, false);
                        Incoming::Keep(mix)
                    }
                }
            })
            .collect();
        let room = Vec::with_capacity(list.len());
        self.send_tracks(Cmd::Tracks { list, room });
    }

    /// `keep_notes`: sent without them (#5324), the track plays the notes it has
    pub fn set_track(&mut self, t: &Track, keep_notes: bool) {
        if !self.keys.contains_key(&t.id) {
            return;
        }
        // Set up here, as Track::new does for a new track
        let inst = self.instrument_for(t).map(|mut i| {
            i.set_synth(&t.synth);
            i.set_sound(&t.sound);
            i.set_fm(&t.fm);
            i.set_pieces(&Pieces::of(t));
            i
        });
        let new_inst = inst.is_some();
        let mut mix = self.mix_with_clips(t);
        mix.keep_notes = keep_notes;
        mix.chain = self.chain_for(t.id, &mix, false);
        mix.new_groups = self.groups_for(t, &mix, new_inst);
        self.send_tracks(Cmd::Track(Box::new(mix), inst));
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

    /// Whether each track of the Tracks command sent came with a new instrument
    fn news(rx: &std::sync::mpsc::Receiver<Cmd>) -> Vec<bool> {
        let mut out = Vec::new();
        while let Ok(cmd) = rx.try_recv() {
            if let Cmd::Tracks { list, .. } = cmd {
                out = list.iter().map(|i| matches!(i, Incoming::New(_))).collect();
            }
        }
        out
    }

    #[test]
    fn a_new_soundfont_builds_every_tracks_instrument_again() {
        let (tx, rx) = std::sync::mpsc::sync_channel(16);
        let (_keep, trash) = std::sync::mpsc::sync_channel(16);
        let mut control = Control::new(ControlEnds { tx, trash }, 48000.0, None);
        let sampled = Track { id: 1, kind: crate::project::Kind::Sampled, program: 48, ..Track::default() };
        let p = Project { tracks: vec![sampled, Track { id: 2, ..Track::default() }], ..Project::default() };
        control.set_project(&p);
        assert_eq!(news(&rx), vec![true, true]);
        control.set_project(&p);
        assert_eq!(news(&rx), vec![false, false], "an unchanged song keeps its instruments");
        // The window sends the song again after {"cmd": "soundfont"}: the instruments are the new bank's
        control.set_bank(None);
        control.set_project(&p);
        assert_eq!(news(&rx), vec![true, true]);
    }

    #[test]
    fn a_track_sent_without_notes_keeps_them() {
        // A knob's step (#5324): the window leaves the notes out, and the track plays on with the ones it has
        let (ce, ee) = engine::link();
        let mut engine = Engine::new(48000.0, ee, Arc::new(Shared::default()));
        let mut control = Control::new(ce, 48000.0, None);
        let notes = (0..8).map(|i| crate::project::Note { t: i as f64, len: 0.5, key: 60, vel: 100, fx: 0 }).collect();
        let t = Track { id: 1, notes, ..Track::default() };
        control.set_project(&Project { tracks: vec![t.clone()], ..Project::default() });
        let (mut l, mut r) = (vec![0f32; 64], vec![0f32; 64]);
        engine.render(&mut l, &mut r);
        assert_eq!(engine.note_count(1), 8);
        control.set_track(&Track { volume: 0.3, notes: Vec::new(), ..t.clone() }, true);
        engine.render(&mut l, &mut r);
        assert_eq!(engine.note_count(1), 8, "kept");
        // Sent with notes, even none, they are the track's
        control.set_track(&Track { notes: Vec::new(), ..t }, false);
        engine.render(&mut l, &mut r);
        assert_eq!(engine.note_count(1), 0);
    }
}
