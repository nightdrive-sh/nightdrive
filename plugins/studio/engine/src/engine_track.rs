// A track as the audio thread has it (engine.rs): its mix and notes as the control side sends them (TrackMix), and its
// instrument, its notes' own effects (#5367) and its chain, with what a new mix changes in them (update). Its own file so
// engine.rs holds the song's timing and the mix.
use crate::clips::ClipPlay;
use crate::fx_chain::{FxChain, FxSetting};
use crate::instrument::Instrument;
use crate::mix_glide::MixGlide;
use crate::note_fx::{self, Group, GroupMix, NewGroups};
use crate::pieces::Pieces;
use crate::project::{FmParams, Note, SoundParams, SynthParams};

/// Song notes a track can have sounding at once: every MIDI key on its own instrument and on a few groups' (a note past
/// it isn't started, so the list never grows on the audio thread)
pub(crate) const SOUNDING: usize = 512;

/// A track's mix and notes: everything about it but the instrument object
pub struct TrackMix {
    pub id: u32,
    pub volume: f32,
    pub pan: f32,
    pub mute: bool,
    pub solo: bool,
    pub synth: SynthParams,
    pub sound: SoundParams,
    pub fm: FmParams,
    /// A drum track's pieces' levels and places (#5431)
    pub pieces: Pieces,
    /// Sorted by start
    pub notes: Vec<Note>,
    /// Its effects' knobs and switches, in order (#5299)
    pub effects: Vec<FxSetting>,
    /// A chain of another shape (an effect added, taken away or moved), built on the control side: it replaces the
    /// track's, and the old one goes back in its place to be dropped there
    pub chain: Option<Box<FxChain>>,
    /// An audio track's clips, their files read on the control side (#5318)
    pub clips: Vec<ClipPlay>,
    /// Sent without its notes (a knob's step, #5324): the track keeps the ones it has
    pub keep_notes: bool,
    /// Its note-effect groups' settings (#5367, note_fx.rs)
    pub groups: Vec<GroupMix>,
    /// Groups of a new shape, built on the control side: they replace the track's, the old ones going back here
    pub new_groups: Option<Box<NewGroups>>,
}

/// The master's effects (#5382) as the control side sends them: their settings, and a chain of another shape built
/// there (None: the engine's goes on), whose place the old one takes to be dropped there
pub struct MasterMix {
    pub effects: Vec<FxSetting>,
    pub chain: Option<Box<FxChain>>,
}

pub struct Track {
    pub(crate) mix: TrackMix,
    pub(crate) inst: Box<dyn Instrument>,
    /// Song notes sounding now, with the beat they end at and the note-effect group playing them (0: the track's own
    /// instrument). Both lists have room for every MIDI key (Track::new), this one a few times over for the groups.
    pub(crate) sounding: Vec<(u8, f64, u32)>,
    /// Notes from outside with a duration: key, samples left and the note-effect group playing them (0: its own)
    pub(crate) timed: Vec<(u8, usize, u32)>,
    /// The mix levels the audio is at, gliding to the mix's (#5315)
    pub(crate) levels: MixGlide,
    /// Its effects, which its sound goes through before the mix (#5299)
    pub(crate) chain: Box<FxChain>,
    /// Its notes' own effects (#5367): each group's instrument and chain, mixed in before the chain above
    pub(crate) groups: Vec<Group>,
}

/// The instrument that plays a note of group `g` (0, or one the track no longer has: its own)
pub(crate) fn inst_of<'a>(
    inst: &'a mut Box<dyn Instrument>,
    groups: &'a mut [Group],
    g: u32,
) -> &'a mut dyn Instrument {
    match groups.iter_mut().find(|x| x.id == g) {
        Some(x) if g != 0 => x.inst.as_mut(),
        _ => inst.as_mut(),
    }
}

impl Track {
    /// On the control side: the instrument set up and the lists given their room before the audio thread has it
    pub fn new(mix: TrackMix, mut inst: Box<dyn Instrument>) -> Self {
        inst.set_synth(&mix.synth);
        inst.set_sound(&mix.sound);
        inst.set_fm(&mix.fm);
        inst.set_pieces(&mix.pieces);
        let levels = MixGlide::at(&mix);
        let mut mix = mix;
        let mut chain = mix.chain.take().unwrap_or_else(|| Box::new(FxChain::empty()));
        chain.set(&mix.effects);
        let mut groups = mix.new_groups.take().map(|g| g.list).unwrap_or_default();
        note_fx::set(&mut groups, &mix.groups);
        Track {
            mix,
            inst,
            sounding: Vec::with_capacity(SOUNDING),
            timed: Vec::with_capacity(128),
            levels,
            chain,
            groups,
        }
    }

    pub(crate) fn release(&mut self) {
        for (key, _, g) in self.sounding.drain(..) {
            inst_of(&mut self.inst, &mut self.groups, g).note_off(key);
        }
    }

    /// Swaps the new mix in: `mix` holds the old one after, its notes not freed here
    pub(crate) fn update(&mut self, mix: &mut TrackMix) {
        if mix.keep_notes {
            // Moved, not copied: the empty list sent goes back with the old mix
            std::mem::swap(&mut mix.notes, &mut self.mix.notes);
        }
        if let Some(mut new) = mix.new_groups.take() {
            // Groups of a new shape: what they share with the old ones goes on (note_fx::adopt), the notes of a group
            // whose instrument is new are let go on the old one first, and the old list goes back with the old mix
            note_fx::adopt(&mut new.list, &mut self.groups, new.keep_inst);
            let keep = new.keep_inst;
            let (inst, groups) = (&mut self.inst, &mut self.groups);
            self.sounding.retain(|&(key, _, g)| {
                let kept = g == 0 || (keep && new.list.iter().any(|x| x.id == g));
                if !kept {
                    inst_of(inst, groups, g).note_off(key);
                }
                kept
            });
            // A note played from outside on a group that goes (#5373): let go the same way
            self.timed.retain(|&(key, _, g)| {
                let kept = g == 0 || (keep && new.list.iter().any(|x| x.id == g));
                if !kept {
                    inst_of(inst, groups, g).note_off(key);
                }
                kept
            });
            std::mem::swap(&mut new.list, &mut self.groups);
            mix.new_groups = Some(new);
        }
        if mix.synth != self.mix.synth {
            self.inst.set_synth(&mix.synth);
            self.groups.iter_mut().for_each(|g| g.inst.set_synth(&mix.synth));
        }
        if mix.sound != self.mix.sound {
            self.inst.set_sound(&mix.sound);
            self.groups.iter_mut().for_each(|g| g.inst.set_sound(&mix.sound));
        }
        if mix.fm != self.mix.fm {
            self.inst.set_fm(&mix.fm);
            self.groups.iter_mut().for_each(|g| g.inst.set_fm(&mix.fm));
        }
        if mix.pieces != self.mix.pieces {
            self.inst.set_pieces(&mix.pieces);
            self.groups.iter_mut().for_each(|g| g.inst.set_pieces(&mix.pieces));
        }
        if (mix.mute && !self.mix.mute) || mix.notes.len() < self.mix.notes.len() {
            // Muted, or notes taken away: let go of what sounds, so nothing hangs
            self.release();
        }
        let chain = mix.chain.take();
        std::mem::swap(&mut self.mix, mix);
        // A clip's gain changed glides from where it was (#5319): the same clip in the old list gives its level
        for c in self.mix.clips.iter_mut() {
            if let Some(old) = mix.clips.iter().find(|o| c.same_place(o)) {
                c.now = old.now;
            }
        }
        if let Some(mut chain) = chain {
            chain.adopt(&mut self.chain);
            mix.chain = Some(std::mem::replace(&mut self.chain, chain));
        }
        self.chain.set(&self.mix.effects);
        note_fx::set(&mut self.groups, &self.mix.groups);
    }
}
