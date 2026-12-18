// Effects on some of a track's notes (#5367): the notes whose `fx` names one of the track's `noteFx` groups play on an
// instrument of the group's own, the same as the track's, and its sound goes through the group's effect chain, then
// into the track before the track's own effects and mix. So a filter sweep on three notes of a lead changes those three
// and leaves the rest as they were, and a group's reverb rings on past its last note as a track's does.
//
// A group's own instrument, rather than its voices picked out of the track's, as an instrument renders all its voices
// into one sound. Built on the control side whenever the groups' shape changes (their ids and their chains' kinds, or the
// track's instrument), as a track's chain is; a knob turned only sets the chain it has. On the audio thread a new list of
// groups takes over from the old one what it shares with it, by id: the instrument and its voices (when the track's
// instrument is still of the same kind) and the chain's sound and tails (FxChain::adopt), so adding an effect to one
// group doesn't cut the notes another is playing. A quiet group costs its idle instrument's render and nothing for its
// chain, which skips silence (#5324).
use crate::fx_chain::{self, FxChain, FxSetting};
use crate::instrument::{self, Instrument};
use crate::project::Track;
use crate::sampled::SoundBank;

/// A group on the audio thread
pub struct Group {
    pub id: u32,
    pub inst: Box<dyn Instrument>,
    pub chain: Box<FxChain>,
}

/// A group's knobs and switches, as the song has them: sent with every change of the track
#[derive(Clone, Debug, PartialEq)]
pub struct GroupMix {
    pub id: u32,
    pub effects: Vec<FxSetting>,
}

/// Groups of a new shape, built on the control side. keep_inst: the track's instrument is the one the audio side has,
/// so a group that was there before goes on with its own (and its voices)
pub struct NewGroups {
    pub list: Vec<Group>,
    pub keep_inst: bool,
}

/// The track's groups, in the song's order. Every one the song lists, used by a note or not: a knob's step sends the
/// track without its notes (#5324), and the groups mustn't go with them. The window keeps none that no note uses.
pub fn settings_of(t: &Track) -> Vec<GroupMix> {
    t.note_fx
        .iter()
        .filter(|g| g.id != 0)
        .map(|g| GroupMix { id: g.id, effects: fx_chain::settings_of(&g.effects) })
        .collect()
}

/// What decides the group objects: a change here builds them anew (control.rs), anything else only sets their knobs
pub fn shape_key(t: &Track, groups: &[GroupMix]) -> String {
    let shapes: Vec<String> = groups.iter().map(|g| format!("{}:{}", g.id, fx_chain::shape_key(&g.effects))).collect();
    format!("{}|{}", t.instrument_key(), shapes.join(";"))
}

/// Each group with an instrument of the track's kind and its chain, set as the song has them. `room`: for each, the
/// effects of the chain it replaces that may fade out (FxChain::with_room)
pub fn build(t: &Track, groups: &[GroupMix], sr: f32, tempo: f64, bank: Option<&SoundBank>, room: usize) -> Vec<Group> {
    groups
        .iter()
        .map(|g| {
            let mut inst = instrument::build(t, sr, bank);
            inst.set_synth(&t.synth);
            inst.set_sound(&t.sound);
            inst.set_fm(&t.fm);
            inst.set_pieces(&crate::pieces::Pieces::of(t));
            Group { id: g.id, inst, chain: Box::new(FxChain::with_room(&g.effects, sr, tempo, room)) }
        })
        .collect()
}

/// On the audio thread, as `new` replaces `old`: a group in both takes over the old one's instrument (keep_inst) and its
/// chain's sound. Only boxes are swapped: `old` keeps what is swapped out, to be dropped on the control side.
pub fn adopt(new: &mut [Group], old: &mut [Group], keep_inst: bool) {
    for g in new.iter_mut() {
        if let Some(o) = old.iter_mut().find(|o| o.id == g.id) {
            if keep_inst {
                std::mem::swap(&mut g.inst, &mut o.inst);
            }
            g.chain.adopt(&mut o.chain);
        }
    }
}

/// The settings sent for each group set on the chain it has (one of another shape comes with a new list)
pub fn set(groups: &mut [Group], mix: &[GroupMix]) {
    for g in groups.iter_mut() {
        if let Some(m) = mix.iter().find(|m| m.id == g.id) {
            g.chain.set(&m.effects);
        }
    }
}

/// How long the groups' effects ring on after their last note, for an export's tail (render.rs): the longest
pub fn tail_secs(t: &Track, tempo: f64) -> f64 {
    settings_of(t).iter().map(|g| fx_chain::tail_secs(&g.effects, tempo)).fold(0.0, f64::max)
}
