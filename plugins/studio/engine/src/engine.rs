// The sound itself, owned by the audio thread (or by an export's render loop): the tracks' instruments, the transport
// that plays their notes on time, the mix and the master's effects. The control side (control.rs) changes it only
// through Cmd messages, read at the start of each block, so nothing here ever waits on a lock. Nor does it allocate or
// free: what a message replaces (an instrument, a track's notes, the message's own boxes) goes back as Trash for the
// control side to drop, as a SoundFont player freed here could make the sound crackle (#5185).
use crate::click::Click;
use crate::clips;
use crate::fx;
use crate::fx_chain::FxChain;
use crate::mix_glide::{self, MixGlide};
use std::sync::atomic::Ordering;
use std::sync::mpsc::{Receiver, SyncSender};
use std::sync::Arc;

/// Notes start and stop on these boundaries: 32 samples is under a millisecond, which no one hears, and lets the
/// instruments render in blocks
const CHUNK: usize = crate::fx_chain::BLOCK;
/// The tempos the engine plays: a song outside them plays at the nearest (render.rs exports it so too)
pub const TEMPO_MIN: f64 = 20.0;
pub const TEMPO_MAX: f64 = 400.0;

/// Every sample a number: NaN and infinity both fail. A block is 32 samples a side, so this costs next to nothing.
#[inline]
fn finite(l: &[f32], r: &[f32]) -> bool {
    l.iter().chain(r.iter()).all(|v| v.is_finite())
}

pub struct Global {
    pub tempo: f64,
    /// The metronome's accent falls on each bar's first beat
    pub beats_per_bar: u32,
    pub loop_start: f64,
    pub loop_end: f64,
}

pub use crate::engine_msg::*;
pub use crate::engine_track::{MasterMix, Track, TrackMix};
use crate::engine_track::inst_of;

pub struct Engine {
    sr: f32,
    rx: Receiver<Cmd>,
    trash: SyncSender<Trash>,
    shared: Arc<Shared>,
    tracks: Vec<Track>,
    tempo: f64,
    beats_per_bar: u32,
    loop_range: (f64, f64),
    beat: f64,
    playing: bool,
    /// The metronome on, and its volume, which a count-in clicks at even with it off (#5378)
    metronome: bool,
    click_volume: f32,
    /// The beat a count-in leads up to, while it does: clicks until then, and the take's start (heard_from) there
    count_to: Option<f64>,
    /// MixGlide's step a sample at this rate
    glide: f32,
    click: Click,
    /// The master's effects (#5382): the whole mix goes through them before the click and the limiter
    master: Box<FxChain>,
    master_fx: Vec<crate::fx_chain::FxSetting>,
    scratch: [[f32; CHUNK]; 4],
    /// The chunk's stretches of the song, for the clips: its first frame's beat, and from which frame for how many (two
    /// when the loop comes round in it, none when stopped)
    segs: [(f64, usize, usize); 2],
    nsegs: usize,
    /// When the song began to be heard this time it plays (the clock's ns; 0 stopped): Play sets it again
    heard_from: u64,
}

impl Engine {
    pub fn new(sr: f32, ends: EngineEnds, shared: Arc<Shared>) -> Self {
        Engine {
            sr,
            rx: ends.rx,
            trash: ends.trash,
            shared,
            tracks: Vec::new(),
            tempo: 110.0,
            beats_per_bar: 4,
            loop_range: (0.0, 32.0),
            beat: 0.0,
            playing: false,
            metronome: false,
            click_volume: 0.6,
            count_to: None,
            glide: MixGlide::coef(sr),
            click: Click::new(sr),
            master: Box::new(FxChain::empty()),
            master_fx: Vec::new(),
            scratch: [[0.0; CHUNK]; 4],
            segs: [(0.0, 0, 0); 2],
            nsegs: 0,
            heard_from: 0,
        }
    }

    /// Full (the control side has stopped reading) or gone, it is dropped here after all: rarely, and better than kept
    fn discard(&self, t: Trash) {
        let _ = self.trash.try_send(t);
    }

    #[cfg(test)]
    pub fn track_ids(&self) -> Vec<u32> {
        self.tracks.iter().map(|t| t.mix.id).collect()
    }

    #[cfg(test)]
    pub fn note_count(&self, id: u32) -> usize {
        self.tracks.iter().find(|t| t.mix.id == id).map_or(0, |t| t.mix.notes.len())
    }

    #[cfg(test)]
    pub fn chain_kinds(&self, id: u32) -> Vec<crate::fx_kinds::FxKind> {
        self.tracks.iter().find(|t| t.mix.id == id).map(|t| t.chain.kinds()).unwrap_or_default()
    }

    #[cfg(test)]
    pub fn master_kinds(&self) -> Vec<crate::fx_kinds::FxKind> {
        self.master.kinds()
    }

    #[cfg(test)]
    pub fn group_ids(&self, id: u32) -> Vec<u32> {
        self.tracks.iter().find(|t| t.mix.id == id).map(|t| t.groups.iter().map(|g| g.id).collect()).unwrap_or_default()
    }

    fn find(&mut self, id: u32) -> Option<&mut Track> {
        self.tracks.iter_mut().find(|t| t.mix.id == id)
    }

    fn release_song_notes(&mut self) {
        for t in self.tracks.iter_mut() {
            t.release();
        }
    }

    fn apply(&mut self, cmd: Cmd) {
        match cmd {
            Cmd::Tracks { mut list, room } => {
                // The new list goes into the room sent for it, so pushing never grows it here
                let mut old = std::mem::replace(&mut self.tracks, room);
                for item in list.iter_mut() {
                    match std::mem::replace(item, Incoming::Spent) {
                        Incoming::Keep(mut mix) => {
                            if let Some(i) = old.iter().position(|t| t.mix.id == mix.id) {
                                let mut t = old.swap_remove(i);
                                t.update(&mut mix);
                                self.tracks.push(t);
                            }
                            // The old mix goes back in its slot, to be dropped with the list
                            *item = Incoming::Keep(mix);
                        }
                        Incoming::New(t) => self.tracks.push(t),
                        Incoming::Spent => {}
                    }
                }
                // What is left in old: the tracks taken away, instruments and all
                self.discard(Trash::Tracks(old));
                self.discard(Trash::List(list));
            }
            Cmd::Track(mut mix, inst) => {
                let mut replaced = None;
                if let Some(t) = self.find(mix.id) {
                    if let Some(inst) = inst {
                        replaced = Some(std::mem::replace(&mut t.inst, inst));
                        t.sounding.clear();
                        // The groups' own notes are update()'s to let go, with the groups
                        t.timed.retain(|e| e.2 != 0);
                    }
                    t.update(&mut mix);
                } else if let Some(inst) = inst {
                    replaced = Some(inst);
                }
                if let Some(inst) = replaced {
                    self.discard(Trash::Inst(inst));
                }
                // Holds the track's old mix now
                self.discard(Trash::Mix(mix));
            }
            Cmd::Global(g) => {
                self.tempo = g.tempo.clamp(TEMPO_MIN, TEMPO_MAX);
                self.beats_per_bar = g.beats_per_bar.max(1);
                self.loop_range = (g.loop_start, g.loop_end.max(g.loop_start + 0.25));
                self.discard(Trash::Global(g));
            }
            Cmd::Master(mut m) => {
                // A chain of a new shape takes over what it shares with the old one (its tails go on), as a track's
                if let Some(mut chain) = m.chain.take() {
                    chain.adopt(&mut self.master);
                    m.chain = Some(std::mem::replace(&mut self.master, chain));
                }
                // Swapped, not copied: the old settings go back in the message
                std::mem::swap(&mut self.master_fx, &mut m.effects);
                self.master.set(&self.master_fx);
                self.discard(Trash::Master(m));
            }
            Cmd::Play(from) => {
                self.release_song_notes();
                self.beat = from.max(0.0);
                self.playing = true;
                self.heard_from = 0;
                self.count_to = None;
            }
            Cmd::CountIn { from, to } => {
                self.release_song_notes();
                // A start the song never reaches (at or past where it plays round) would count forever: the count
                // leads to the loop's start instead, as far before it
                let (ls, le) = self.loop_range;
                let lead = (to - from).max(0.0);
                let to = if to >= le { ls } else { to.max(0.0) };
                self.beat = to - lead;
                self.playing = true;
                self.heard_from = 0;
                self.count_to = Some(to);
            }
            Cmd::Stop => {
                // Stop while stopped is the panic button: everything silent at once, the echoes too
                let hard = !self.playing;
                self.playing = false;
                self.count_to = None;
                self.click.silence();
                self.release_song_notes();
                for t in self.tracks.iter_mut() {
                    t.inst.all_off(hard);
                    t.timed.clear();
                    for g in t.groups.iter_mut() {
                        g.inst.all_off(hard);
                        if hard {
                            g.chain.clear();
                        }
                    }
                    if hard {
                        t.chain.clear();
                    }
                }
                if hard {
                    self.master.clear();
                }
            }
            Cmd::Locate(b) => {
                self.release_song_notes();
                // A count cut short: the take's stretch begins now, not when the count would have ended
                if self.count_to.take().is_some() {
                    self.heard_from = 0;
                }
                self.beat = b.max(0.0);
            }
            Cmd::NoteOn { track, key, vel, secs, fx } => {
                let sr = self.sr;
                if let Some(t) = self.find(track) {
                    // As schedule() picks it: the group's instrument when the track has the group, else its own
                    let g = if fx != 0 && t.groups.iter().any(|x| x.id == fx) { fx } else { 0 };
                    inst_of(&mut t.inst, &mut t.groups, g).note_on(key, vel);
                    if let Some(s) = secs {
                        t.timed.retain(|&(k, _, tg)| !(k == key && tg == g));
                        t.timed.push((key, (s * sr) as usize, g));
                    }
                }
            }
            Cmd::NoteOff { track, key } => {
                if let Some(t) = self.find(track) {
                    t.inst.note_off(key);
                }
            }
            Cmd::Wheel { track, value } => {
                if let Some(t) = self.find(track) {
                    t.inst.wheel(value);
                    for g in t.groups.iter_mut() {
                        g.inst.wheel(value);
                    }
                }
            }
            Cmd::Bend { track, semis } => {
                if let Some(t) = self.find(track) {
                    t.inst.bend(semis);
                    // Its notes with their own effects too (#5367): they are the same track's
                    for g in t.groups.iter_mut() {
                        g.inst.bend(semis);
                    }
                }
            }
            Cmd::Metronome { on, volume } => {
                self.metronome = on;
                self.click_volume = volume.clamp(0.0, 1.0);
                if !on && self.count_to.is_none() {
                    self.click.silence();
                }
            }
        }
    }
    /// The song's notes that start in [b0, b1), and those that end there
    fn schedule(&mut self, b0: f64, b1: f64) {
        let any_solo = self.tracks.iter().any(|t| t.mix.solo);
        for t in self.tracks.iter_mut() {
            let mut i = 0;
            while i < t.sounding.len() {
                if t.sounding[i].1 <= b1 {
                    let (key, _, g) = t.sounding.swap_remove(i);
                    inst_of(&mut t.inst, &mut t.groups, g).note_off(key);
                } else {
                    i += 1;
                }
            }
            if t.mix.mute || (any_solo && !t.mix.solo) {
                continue;
            }
            let start = t.mix.notes.partition_point(|n| n.t < b0);
            for n in t.mix.notes[start..].iter().take_while(|n| n.t < b1) {
                // A note of a group the track has plays on the group's instrument, any other on the track's own
                let g = if n.fx != 0 && t.groups.iter().any(|x| x.id == n.fx) { n.fx } else { 0 };
                if let Some(i) = t.sounding.iter().position(|&(k, _, sg)| k == n.key && sg == g) {
                    t.sounding.swap_remove(i);
                    inst_of(&mut t.inst, &mut t.groups, g).note_off(n.key);
                }
                if t.sounding.len() < t.sounding.capacity() {
                    inst_of(&mut t.inst, &mut t.groups, g).note_on(n.key, n.vel);
                    t.sounding.push((n.key, n.t + n.len.max(0.01), g));
                }
            }
        }
    }

    /// A beat in [b0, b1) gets the metronome's click, `before` samples into the block plus how far into [b0, b1) it is
    /// During a count-in the beats before its end click with the metronome off too.
    fn tick(&mut self, b0: f64, b1: f64, before: f64, per_sample: f64) {
        let k = b0.ceil();
        let counting = self.count_to.is_some_and(|to| k < to);
        if !self.metronome && !counting {
            return;
        }
        if k < b1 {
            let at = before + (k - b0) / per_sample;
            self.click.trigger(at as usize, (k as i64).rem_euclid(self.beats_per_bar as i64) == 0);
        }
    }

    fn advance(&mut self, frames: usize) {
        self.nsegs = 0;
        if !self.playing {
            return;
        }
        let per_sample = self.tempo / 60.0 / self.sr as f64;
        let beats = frames as f64 * per_sample;
        let (ls, le) = self.loop_range;
        if self.beat >= le || (self.beat < 0.0 && self.count_to.is_none()) {
            self.beat = ls;
        }
        let b1 = self.beat + beats;
        // The count-in's end reached in this chunk: the clicks it forced stop there, recording takes over (after
        // this chunk's tick, which still counts the beats before it)
        let count_ends = self.count_to.is_some_and(|to| b1 > to);
        if b1 >= le {
            self.schedule(self.beat, le);
            self.tick(self.beat, le, 0.0, per_sample);
            self.release_song_notes();
            let before = (le - self.beat) / per_sample;
            let split = (before.ceil() as usize).min(frames);
            self.segs = [(self.beat, 0, split), (ls + (split as f64 - before) * per_sample, split, frames - split)];
            self.nsegs = 2;
            self.beat = ls + (b1 - le);
            self.schedule(ls, self.beat);
            self.tick(ls, self.beat, before, per_sample);
        } else {
            self.segs[0] = (self.beat, 0, frames);
            self.nsegs = 1;
            self.schedule(self.beat, b1);
            self.tick(self.beat, b1, 0.0, per_sample);
            self.beat = b1;
        }
        if count_ends {
            self.count_to = None;
        }
    }

    fn chunk(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.advance(n);
        let glide = self.glide;
        let any_solo = self.tracks.iter().any(|t| t.mix.solo);
        let bps = self.tempo / 60.0;
        let (sr, segs) = (self.sr, &self.segs[..self.nsegs]);
        let [tl, tr, gl, gr] = &mut self.scratch;
        l.fill(0.0);
        r.fill(0.0);
        for (j, t) in self.tracks.iter_mut().enumerate() {
            let mut k = 0;
            while k < t.timed.len() {
                if t.timed[k].1 <= n {
                    let (key, _, g) = t.timed.swap_remove(k);
                    inst_of(&mut t.inst, &mut t.groups, g).note_off(key);
                } else {
                    t.timed[k].1 -= n;
                    k += 1;
                }
            }
            t.inst.render(&mut tl[..n], &mut tr[..n]);
            // Its notes' own effects (#5367): each group's instrument through the group's chain, added to the track's
            // sound before its own chain. One that goes wrong is cleared and its block dropped, as below.
            for g in t.groups.iter_mut() {
                g.inst.render(&mut gl[..n], &mut gr[..n]);
                g.chain.process(&mut gl[..n], &mut gr[..n], self.tempo);
                if !finite(&gl[..n], &gr[..n]) {
                    g.inst.all_off(true);
                    g.chain.clear();
                    continue;
                }
                for i in 0..n {
                    tl[i] += gl[i];
                    tr[i] += gr[i];
                }
            }
            // An audio track's clips, where the song is (#5318); muted and soloed as song notes are
            if !t.mix.clips.is_empty() && !t.mix.mute && (!any_solo || t.mix.solo) {
                for &(beat, from, len) in segs {
                    let (a, b) = (&mut tl[from..from + len], &mut tr[from..from + len]);
                    clips::render(&mut t.mix.clips, beat, bps / sr as f64, bps, sr, glide, a, b);
                }
            }
            if !finite(&tl[..n], &tr[..n]) {
                // A sample that isn't a number would stay in every filter it reaches, the master's effects' too,
                // and silence the whole song until it is opened again: this track's block is dropped and the
                // track stopped hard, which clears its state, so it plays again with its next note (#5295)
                tl[..n].fill(0.0);
                tr[..n].fill(0.0);
                t.inst.all_off(true);
                // Its own instrument's notes: a group's play on (theirs was checked above)
                t.sounding.retain(|e| e.2 != 0);
                t.timed.retain(|e| e.2 != 0);
            }
            // The track's own effects, then its mix (#5299). One that goes wrong is cleared, its block dropped, as
            // the instrument is above
            if !t.chain.is_empty() {
                t.chain.process(&mut tl[..n], &mut tr[..n], self.tempo);
                if !finite(&tl[..n], &tr[..n]) {
                    tl[..n].fill(0.0);
                    tr[..n].fill(0.0);
                    t.chain.clear();
                }
            }
            // Mute and solo act in schedule(): a muted track's song notes never start, while what is played on it
            // live (a MIDI key, a note drawn) still sounds
            // Volume and Pan glide to a new setting rather than step there, which clicked (#5315)
            let to = mix_glide::targets(&t.mix);
            let settled = t.levels.settled(&to);
            let mut peak = 0f32;
            for i in 0..n {
                let [gl, gr] = if settled { to } else { t.levels.step(&to, glide) };
                let (a, b) = (tl[i] * gl, tr[i] * gr);
                peak = peak.max(a.abs()).max(b.abs());
                l[i] += a;
                r[i] += b;
            }
            // Its meter, after volume and pan; one writer, so a load and a store keep the highest until the control
            // side swaps it out
            if let Some(m) = self.shared.meters.get(j) {
                m.id.store(t.mix.id, Ordering::Relaxed);
                let old = f32::from_bits(m.peak.load(Ordering::Relaxed));
                if peak > old {
                    m.peak.store(peak.to_bits(), Ordering::Relaxed);
                }
            }
        }
        // The master's effects over the whole mix (#5382). One that goes wrong is cleared and its block dropped, as a
        // track's are: the song plays on
        if !self.master.is_empty() {
            self.master.process(l, r, self.tempo);
            if !finite(l, r) {
                l.fill(0.0);
                r.fill(0.0);
                self.master.clear();
            }
        }
        // The click dry, over the effects (none of the master's on it), then the limiter over it all
        if self.metronome || self.count_to.is_some() || self.click.sounding() {
            self.click.render(l, r, self.click_volume);
        }
        for i in 0..n {
            l[i] = fx::limit(l[i]);
            r[i] = fx::limit(r[i]);
        }
    }

    pub fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        self.render_at(l, r, None);
    }

    /// The same, saying when its first sample is heard (the clock's nanoseconds): the live output's, whose word a take's
    /// timing goes by (clock.rs)
    pub fn render_at(&mut self, l: &mut [f32], r: &mut [f32], heard_ns: Option<u64>) {
        while let Ok(cmd) = self.rx.try_recv() {
            self.apply(cmd);
        }
        if let Some(ns) = heard_ns {
            // The beat the first sample plays: a loop's start if the play position is past its end (advance())
            let (ls, le) = self.loop_range;
            let counting = self.count_to.is_some();
            let beat = if self.beat >= le || (self.beat < 0.0 && !counting) { ls } else { self.beat };
            let bps = if self.playing { self.tempo / 60.0 } else { 0.0 };
            if !self.playing {
                self.heard_from = 0;
            } else if let (Some(to), true) = (self.count_to, bps > 0.0) {
                // Counting in (#5378): the stretch a take may start in begins when the count's end is heard, so
                // nothing captured during the count is recorded and the take starts exactly on it (capture.rs)
                self.heard_from = ns + ((to - beat).max(0.0) / bps * 1e9) as u64;
            } else if self.heard_from == 0 {
                self.heard_from = ns;
            }
            self.shared.clock.publish(ns, beat, bps, self.heard_from);
        }
        let mut peak = 0f32;
        let mut done = 0;
        while done < l.len() {
            let n = CHUNK.min(l.len() - done);
            self.chunk(&mut l[done..done + n], &mut r[done..done + n]);
            // The loop came round in this chunk: the song's stretch heard from then on begins there, so a take
            // started just before isn't placed by a reading from after it, a whole loop early (review)
            if let (Some(ns), 2) = (heard_ns, self.nsegs) {
                self.heard_from = ns + ((done + self.segs[1].1) as f64 * 1e9 / self.sr as f64) as u64;
            }
            for i in done..done + n {
                peak = peak.max(l[i].abs()).max(r[i].abs());
            }
            done += n;
        }
        self.shared.beat.store(self.beat.to_bits(), Ordering::Relaxed);
        self.shared.playing.store(self.playing, Ordering::Relaxed);
        self.shared.counting.store(self.count_to.is_some(), Ordering::Relaxed);
        // The places past the last track hold none (taken away): their meters are left out
        for m in self.shared.meters.iter().skip(self.tracks.len()) {
            m.id.store(0, Ordering::Relaxed);
        }
        let old = f32::from_bits(self.shared.peak.load(Ordering::Relaxed));
        self.shared.peak.store(old.max(peak).to_bits(), Ordering::Relaxed);
    }
}
