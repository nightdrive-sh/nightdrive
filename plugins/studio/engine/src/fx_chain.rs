// A track's effects in a chain (#5299): its sound goes through each in turn, before Volume and Pan. The master's are
// one too (#5382), over the whole mix before the limiter.
// The chain is built on the control side whenever its shape (the kinds, in order) changes, as an instrument is, and
// sent to the audio thread whole; a knob turned or an effect switched on or off only sets what the chain already has,
// so neither allocates there (alloc_test.rs).
//
// No change is heard as a step: the knobs glide to a new setting over ~20 ms, block by block (an effect recomputes its
// coefficients from them and ramps its gains across the block), and Off fades the effect out over ~10 ms. Once it is
// all the way off it isn't run at all, so a bypassed effect leaves the sound exactly as it was. A chain of a new shape
// takes over the effects it shares with the old one, their sound and tails and all (adopt): an effect added fades in,
// one taken away fades out, and the rest go on as they were.
//
// A chain whose input has been silent for longer than its effects ring on (their tails down to −100 dB, and a second) is skipped
// until a sound comes, once what it gives out is silent too (#5324): a Reverb on silence cost ~50 µs a buffer on an
// efficiency core. Only a settled chain is skipped (no knob gliding, no effect fading, the tempo it was set for), and a
// change counts as a sound, so a turn while it is quiet is run through; an effect with an LFO moves it on as it would
// have (Effect::skip). What passes meanwhile is the input as it came, below hearing.
use crate::fx_kinds::{self, FxKind, Knobs, KNOBS};
use crate::project::Effect as EffectSetting;

/// The most samples a block has: the engine's chunk (engine.rs CHUNK)
pub const BLOCK: usize = 32;
/// The knobs' glide to a new setting, and Off's fade
const GLIDE_SECS: f32 = 0.02;
const FADE_SECS: f32 = 0.01;
/// A knob this close to its target is put on it
const SNAP: f32 = 1e-4;
/// An input this quiet is silence (−140 dB): far below what any effect's gain could bring up to hearing
const SILENT_IN: f32 = 1e-7;
/// What the chain gives out must be below this (−100 dB) before it is skipped: a tail the estimate missed runs on
const SILENT_OUT: f32 = 1e-5;
/// Added to the effects' tails before a quiet chain is skipped: a compressor's release, a resonant filter's ring
const HOLD_SECS: f64 = 1.0;

/// One effect as the song sets it, with its knobs in the engine's order
#[derive(Clone, Debug, PartialEq)]
pub struct FxSetting {
    pub kind: FxKind,
    pub on: bool,
    pub knobs: Knobs,
}

/// The effects of a track that the engine knows, in order; a `type` from a newer Studio is left out (the song keeps
/// it: project.rs), and a knob left out is at the kind's default
pub fn settings_of(effects: &[EffectSetting]) -> Vec<FxSetting> {
    effects
        .iter()
        .filter_map(|e| {
            let kind = FxKind::from_id(&e.kind)?;
            let mut knobs = kind.defaults();
            for (i, name) in kind.knobs().iter().enumerate() {
                if let Some(v) = e.params.get(*name).and_then(|v| v.as_f64()) {
                    if v.is_finite() {
                        knobs[i] = (v as f32).clamp(0.0, 1.0);
                    }
                }
            }
            Some(FxSetting { kind, on: e.on, knobs })
        })
        .collect()
}

/// What decides the chain object: a change here builds a new one (control.rs), anything else only sets its knobs
pub fn shape_key(s: &[FxSetting]) -> String {
    s.iter().map(|f| f.kind.id()).collect::<Vec<_>>().join(",")
}

/// How long a track's effects ring on above −100 dB, before a quiet chain is skipped (fx_kinds::quiet_secs)
#[cfg(test)]
pub fn quiet_secs(s: &[FxSetting], tempo: f64) -> f64 {
    s.iter().filter(|f| f.on).map(|f| fx_kinds::quiet_secs(f.kind, &f.knobs, tempo)).sum()
}

/// How long a track's effects ring on after its last note, for an export's tail (render.rs): the longest of its
/// delays and reverbs that are on
pub fn tail_secs(s: &[FxSetting], tempo: f64) -> f64 {
    s.iter().filter(|f| f.on).map(|f| fx_kinds::tail_secs(f.kind, &f.knobs, tempo)).sum()
}

struct Slot {
    kind: FxKind,
    fx: Box<dyn fx_kinds::Effect>,
    target: Knobs,
    now: Knobs,
    on: bool,
    /// How much of the effect is heard, 0–1: Off fades it rather than cut it
    wet: f32,
    /// The tempo the effect was last set for (Delay's time follows it)
    tempo: f64,
    /// Taken out of the song while it was heard: kept a moment to fade out, then skipped until the next chain
    /// (adopt), and not one of the song's effects (same_shape and set pass it by)
    leaving: bool,
}

pub struct FxChain {
    slots: Vec<Slot>,
    dry: [[f32; BLOCK]; 2],
    sr: f32,
    /// Samples of silent input since the last sound or change
    quiet: usize,
    /// Skipped until a sound or change comes
    idle: bool,
    /// Off in tests that compare with the chain run all through
    pub skips: bool,
}

impl FxChain {
    /// No effects: nothing allocated
    pub fn empty() -> Self {
        FxChain { slots: Vec::new(), dry: [[0.0; BLOCK]; 2], sr: 48000.0, quiet: 0, idle: false, skips: true }
    }

    /// On the control side: each effect built and set to where the song has it, not gliding there. `room` more
    /// slots are kept free for the effects of the chain it replaces that fade out (adopt), so taking them in never
    /// allocates on the audio thread.
    #[cfg(test)]
    pub fn new(settings: &[FxSetting], sr: f32, tempo: f64) -> Self {
        Self::with_room(settings, sr, tempo, 0)
    }

    pub fn with_room(settings: &[FxSetting], sr: f32, tempo: f64, room: usize) -> Self {
        let mut slots = Vec::with_capacity(settings.len() + room);
        slots.extend(settings.iter().map(|s| {
                let mut fx = s.kind.build(sr);
                fx.set(&s.knobs, tempo);
                Slot {
                    kind: s.kind,
                    fx,
                    target: s.knobs,
                    now: s.knobs,
                    on: s.on,
                    wet: if s.on { 1.0 } else { 0.0 },
                    tempo,
                    leaving: false,
                }
            }));
        FxChain { slots, dry: [[0.0; BLOCK]; 2], sr, quiet: 0, idle: false, skips: true }
    }

    /// On the audio thread, as this chain replaces `old`: each effect of a kind the old chain has (the first not yet
    /// taken, in order) takes over the old one's object, so its sound, tail, knobs and fade go on; what is new fades
    /// in; an old effect left over that is still heard comes along to fade out, in the room kept for it. Only boxes
    /// and slots are moved: `old` keeps what is swapped out, to be dropped on the control side.
    pub fn adopt(&mut self, old: &mut FxChain) {
        // Which of the old chain's slots are taken: a chain longer than 64 effects has the rest built anew
        let mut taken: u64 = 0;
        for s in self.slots.iter_mut() {
            let found = old
                .slots
                .iter()
                .enumerate()
                .position(|(i, o)| i < 64 && taken & (1 << i) == 0 && !o.leaving && o.kind == s.kind);
            match found {
                Some(i) => {
                    taken |= 1 << i;
                    let o = &mut old.slots[i];
                    std::mem::swap(&mut s.fx, &mut o.fx);
                    s.now = o.now;
                    s.wet = o.wet;
                    s.tempo = o.tempo;
                }
                // New to the chain: it fades in rather than start at full
                None => s.wet = 0.0,
            }
        }
        // From the end, so a slot swap_remove moves into place has been looked at already
        for i in (0..old.slots.len()).rev() {
            let gone = i >= 64 || taken & (1 << i) == 0;
            if gone && old.slots[i].wet > 0.0 && self.slots.len() < self.slots.capacity() {
                let mut o = old.slots.swap_remove(i);
                o.on = false;
                o.leaving = true;
                let at = i.min(self.slots.len());
                self.slots.insert(at, o);
            }
        }
    }

    pub fn is_empty(&self) -> bool {
        self.slots.is_empty()
    }

    fn song_slots(&mut self) -> impl Iterator<Item = &mut Slot> {
        self.slots.iter_mut().filter(|s| !s.leaving)
    }

    /// Whether the settings are this chain's effects, in its order: only then can set() take them
    pub fn same_shape(&self, s: &[FxSetting]) -> bool {
        let mine = self.slots.iter().filter(|s| !s.leaving);
        mine.clone().count() == s.len() && mine.zip(s).all(|(a, b)| a.kind == b.kind)
    }

    /// New knobs and switches for the effects it has; settings of another shape are ignored (a new chain comes
    /// with them)
    pub fn set(&mut self, s: &[FxSetting]) {
        if !self.same_shape(s) {
            return;
        }
        for (slot, f) in self.song_slots().zip(s) {
            slot.target = f.knobs;
            slot.on = f.on;
        }
    }

    pub fn clear(&mut self) {
        for s in self.slots.iter_mut() {
            s.fx.clear();
        }
    }

    /// Whether nothing is moving: every knob where it is set, each effect all the way on or off, set for this tempo
    fn settled(&self, tempo: f64) -> bool {
        self.slots
            .iter()
            .all(|s| s.now == s.target && if s.on { s.wet >= 1.0 && s.tempo == tempo } else { s.wet <= 0.0 })
    }

    /// How long its effects ring on after their input stops, in samples, and a margin
    fn hold(&self, tempo: f64) -> usize {
        let tail: f64 = self.slots.iter().filter(|s| s.on).map(|s| fx_kinds::quiet_secs(s.kind, &s.now, tempo)).sum();
        ((tail + HOLD_SECS) * self.sr as f64) as usize
    }

    /// Whether this block can be skipped, the input's silence counted: see the top of the file
    fn skipped(&mut self, l: &[f32], r: &[f32], tempo: f64) -> bool {
        let n = l.len();
        if peak(l, r) > SILENT_IN || !self.settled(tempo) {
            self.quiet = 0;
            self.idle = false;
            return false;
        }
        self.quiet = self.quiet.saturating_add(n);
        if self.idle {
            for s in self.slots.iter_mut().filter(|s| s.on) {
                s.fx.skip(n);
            }
        }
        self.idle
    }

    /// The block (at most BLOCK samples) through each effect in turn
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32], tempo: f64) {
        let n = l.len().min(BLOCK);
        let (l, r) = (&mut l[..n], &mut r[..n]);
        if self.skipped(l, r, tempo) {
            return;
        }
        self.run(l, r, tempo);
        // Quiet for longer than its tails, and silent coming out: skipped from the next block
        if self.skips && self.quiet > 0 && peak(l, r) <= SILENT_OUT && self.quiet >= self.hold(tempo) {
            self.idle = true;
        }
    }

    /// Whether the last block was skipped
    #[cfg(test)]
    pub fn idle(&self) -> bool {
        self.idle
    }

    fn run(&mut self, l: &mut [f32], r: &mut [f32], tempo: f64) {
        let n = l.len();
        let glide = 1.0 - (-(n as f32) / (GLIDE_SECS * self.sr)).exp();
        let fade = n as f32 / (FADE_SECS * self.sr);
        for s in self.slots.iter_mut() {
            if !s.on && s.wet <= 0.0 {
                // Off and faded out: not run, so the sound passes untouched. Its knobs go straight to where they are
                // set, and its memory is cleared when it is switched on again (what it held is from long ago)
                s.now = s.target;
                continue;
            }
            if s.on && s.wet <= 0.0 {
                // Back on: its memory is from long ago, and its knobs may have been turned while it was off, which
                // the effect hasn't been told
                s.fx.clear();
                s.fx.set(&s.now, tempo);
                s.tempo = tempo;
            }
            if s.now != s.target {
                for i in 0..KNOBS {
                    let d = s.target[i] - s.now[i];
                    s.now[i] = if d.abs() < SNAP { s.target[i] } else { s.now[i] + d * glide };
                }
                s.fx.set(&s.now, tempo);
                s.tempo = tempo;
            } else if s.tempo != tempo {
                s.fx.set(&s.now, tempo);
                s.tempo = tempo;
            }
            let from = s.wet;
            let to = if s.on { (from + fade).min(1.0) } else { (from - fade).max(0.0) };
            s.wet = to;
            if from >= 1.0 && to >= 1.0 {
                s.fx.process(l, r);
                continue;
            }
            // Fading in or out: the effect's sound crossfaded with what came in, the share moving sample by sample
            let [dl, dr] = &mut self.dry;
            dl[..n].copy_from_slice(l);
            dr[..n].copy_from_slice(r);
            s.fx.process(l, r);
            for i in 0..n {
                let w = from + (to - from) * (i + 1) as f32 / n as f32;
                l[i] = dl[i] + (l[i] - dl[i]) * w;
                r[i] = dr[i] + (r[i] - dr[i]) * w;
            }
        }
    }

    #[cfg(test)]
    pub fn kinds(&self) -> Vec<FxKind> {
        self.slots.iter().filter(|s| !s.leaving).map(|s| s.kind).collect()
    }
}

/// The loudest sample of a block, both sides
fn peak(l: &[f32], r: &[f32]) -> f32 {
    l.iter().chain(r).fold(0.0, |m, x| m.max(x.abs()))
}
