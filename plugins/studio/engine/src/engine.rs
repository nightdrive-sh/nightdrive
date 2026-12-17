// The sound itself, owned by the audio thread (or by an export's render loop): the tracks' instruments, the transport
// that plays their notes on time, the mix and the shared effects. The control side (control.rs) changes it only
// through Cmd messages, read at the start of each block, so nothing here ever waits on a lock. Nor does it allocate or
// free: what a message replaces (an instrument, a track's notes, the message's own boxes) goes back as Trash for the
// control side to drop, as a SoundFont player freed here could make the sound crackle (#5185).
use crate::click::Click;
use crate::clips::{self, ClipPlay};
use crate::clock::Clock;
use crate::fx::{self, Delay, Reverb};
use crate::fx_chain::{FxChain, FxSetting};
use crate::instrument::Instrument;
use crate::mix_glide::{self, MixGlide};
use crate::project::{DelayParams, FmParams, Note, ReverbParams, SoundParams, SynthParams};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, SyncSender};
use std::sync::Arc;

/// Notes start and stop on these boundaries: 32 samples is under a millisecond, which no one hears, and lets the
/// instruments render in blocks
const CHUNK: usize = crate::fx_chain::BLOCK;
/// The tempos the engine plays: a song outside them plays at the nearest (render.rs exports it so too)
pub const TEMPO_MIN: f64 = 20.0;
pub const TEMPO_MAX: f64 = 400.0;
/// Messages waiting for the audio thread, which reads them every few milliseconds. Bounded, as an unbounded channel
/// frees its blocks on the reader's side; a full one means the audio thread has stopped.
const CMD_ROOM: usize = 1024;
/// Each message leaves at most two pieces of trash
const TRASH_ROOM: usize = 2 * CMD_ROOM + 64;

/// Every sample a number: NaN and infinity both fail. A block is 32 samples a side, so this costs next to nothing.
#[inline]
fn finite(l: &[f32], r: &[f32]) -> bool {
    l.iter().chain(r.iter()).all(|v| v.is_finite())
}

/// A track's mix and notes: everything about it but the instrument object
pub struct TrackMix {
    pub id: u32,
    pub volume: f32,
    pub pan: f32,
    pub reverb: f32,
    pub delay: f32,
    pub mute: bool,
    pub solo: bool,
    pub synth: SynthParams,
    pub sound: SoundParams,
    pub fm: FmParams,
    /// Sorted by start
    pub notes: Vec<Note>,
    /// Its effects' knobs and switches, in order (#5299)
    pub effects: Vec<FxSetting>,
    /// A chain of another shape (an effect added, taken away or moved), built on the control side: it replaces the
    /// track's, and the old one goes back in its place to be dropped there
    pub chain: Option<Box<FxChain>>,
    /// An audio track's clips, their files read on the control side (#5318)
    pub clips: Vec<ClipPlay>,
}

pub struct Global {
    pub tempo: f64,
    /// The metronome's accent falls on each bar's first beat
    pub beats_per_bar: u32,
    pub loop_start: f64,
    pub loop_end: f64,
    pub reverb: ReverbParams,
    pub delay: DelayParams,
}

/// A track in Cmd::Tracks: one the engine has, with its new mix, or a new one, built on the control side
pub enum Incoming {
    Keep(TrackMix),
    New(Track),
    /// Taken by the engine
    Spent,
}

pub enum Cmd {
    /// The whole list of tracks, in order, and an empty Vec with room for them all
    Tracks {
        list: Vec<Incoming>,
        room: Vec<Track>,
    },
    Track(Box<TrackMix>, Option<Box<dyn Instrument>>),
    Global(Box<Global>),
    Play(f64),
    Stop,
    Locate(f64),
    /// A note played from outside the song: a MIDI key, a note drawn, a synth knob turned. With a duration (in
    /// seconds) it stops by itself.
    NoteOn {
        track: u32,
        key: u8,
        vel: u8,
        secs: Option<f32>,
    },
    NoteOff {
        track: u32,
        key: u8,
    },
    /// The metronome (#5300): a click on each beat while playing, at a volume 0–1. Only the live engine is sent it, so
    /// an export (render.rs) never has one.
    Metronome {
        on: bool,
        volume: f32,
    },
}

/// What the audio thread gives back to be dropped elsewhere
// Never read, only held so it is dropped on the control side
#[allow(dead_code)]
pub enum Trash {
    Tracks(Vec<Track>),
    List(Vec<Incoming>),
    Mix(Box<TrackMix>),
    Inst(Box<dyn Instrument>),
    Global(Box<Global>),
}

/// The two ends the control side holds
pub struct ControlEnds {
    pub tx: SyncSender<Cmd>,
    pub trash: Receiver<Trash>,
}

/// The two ends the engine holds
pub struct EngineEnds {
    rx: Receiver<Cmd>,
    trash: SyncSender<Trash>,
}

pub fn link() -> (ControlEnds, EngineEnds) {
    let (tx, rx) = mpsc::sync_channel(CMD_ROOM);
    let (ttx, trx) = mpsc::sync_channel(TRASH_ROOM);
    (ControlEnds { tx, trash: trx }, EngineEnds { rx, trash: ttx })
}

/// Tracks with a level meter of their own (the window's mixer, #5322): the first ones in the song's order
pub const METERS: usize = 32;

/// A track's meter: its id (0: no track in that place) and its loudest sample since the control side last took it
#[derive(Default)]
pub struct Meter {
    pub id: AtomicU32,
    pub peak: AtomicU32,
}

/// What the control side reads back: the play position, the song's level meter and the tracks', and when the speakers
/// play which beat, for a take to land where it was played (#5318)
#[derive(Default)]
pub struct Shared {
    pub beat: AtomicU64,
    pub playing: AtomicBool,
    pub peak: AtomicU32,
    pub meters: [Meter; METERS],
    pub clock: Clock,
}

pub struct Track {
    mix: TrackMix,
    inst: Box<dyn Instrument>,
    /// Song notes sounding now, with the beat they end at (both lists have room for every MIDI key: Track::new)
    sounding: Vec<(u8, f64)>,
    /// Notes from outside with a duration: key and samples left
    timed: Vec<(u8, usize)>,
    /// The mix levels the audio is at, gliding to the mix's (#5315)
    levels: MixGlide,
    /// Its effects, which its sound goes through before the mix (#5299)
    chain: Box<FxChain>,
}

impl Track {
    /// On the control side: the instrument set up and the lists given their room before the audio thread has it
    pub fn new(mix: TrackMix, mut inst: Box<dyn Instrument>) -> Self {
        inst.set_synth(&mix.synth);
        inst.set_sound(&mix.sound);
        inst.set_fm(&mix.fm);
        let levels = MixGlide::at(&mix);
        let mut mix = mix;
        let mut chain = mix.chain.take().unwrap_or_else(|| Box::new(FxChain::empty()));
        chain.set(&mix.effects);
        Track { mix, inst, sounding: Vec::with_capacity(64), timed: Vec::with_capacity(128), levels, chain }
    }
}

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
    metronome: Option<f32>,
    /// MixGlide's step a sample at this rate
    glide: f32,
    click: Click,
    reverb: Reverb,
    delay: Delay,
    scratch: [[f32; CHUNK]; 6],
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
            metronome: None,
            glide: MixGlide::coef(sr),
            click: Click::new(sr),
            reverb: Reverb::new(sr),
            delay: Delay::new(sr),
            scratch: [[0.0; CHUNK]; 6],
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
    pub fn chain_kinds(&self, id: u32) -> Vec<crate::fx_kinds::FxKind> {
        self.tracks.iter().find(|t| t.mix.id == id).map(|t| t.chain.kinds()).unwrap_or_default()
    }

    fn find(&mut self, id: u32) -> Option<&mut Track> {
        self.tracks.iter_mut().find(|t| t.mix.id == id)
    }

    fn release_song_notes(&mut self) {
        for t in self.tracks.iter_mut() {
            for (key, _) in t.sounding.drain(..) {
                t.inst.note_off(key);
            }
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
                                Self::update(&mut t, &mut mix);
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
                        t.timed.clear();
                    }
                    Self::update(t, &mut mix);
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
                self.reverb.set(&g.reverb);
                self.delay.set(&g.delay, self.tempo);
                self.discard(Trash::Global(g));
            }
            Cmd::Play(from) => {
                self.release_song_notes();
                self.beat = from.max(0.0);
                self.playing = true;
                self.heard_from = 0;
            }
            Cmd::Stop => {
                // Stop while stopped is the panic button: everything silent at once, the echoes too
                let hard = !self.playing;
                self.playing = false;
                self.click.silence();
                self.release_song_notes();
                for t in self.tracks.iter_mut() {
                    t.inst.all_off(hard);
                    t.timed.clear();
                    if hard {
                        t.chain.clear();
                    }
                }
                if hard {
                    self.reverb.clear();
                    self.delay.clear();
                }
            }
            Cmd::Locate(b) => {
                self.release_song_notes();
                self.beat = b.max(0.0);
            }
            Cmd::NoteOn { track, key, vel, secs } => {
                let sr = self.sr;
                if let Some(t) = self.find(track) {
                    t.inst.note_on(key, vel);
                    if let Some(s) = secs {
                        t.timed.retain(|(k, _)| *k != key);
                        t.timed.push((key, (s * sr) as usize));
                    }
                }
            }
            Cmd::NoteOff { track, key } => {
                if let Some(t) = self.find(track) {
                    t.inst.note_off(key);
                }
            }
            Cmd::Metronome { on, volume } => {
                self.metronome = on.then_some(volume.clamp(0.0, 1.0));
                if !on {
                    self.click.silence();
                }
            }
        }
    }

    /// Swaps the new mix in: `mix` holds the old one after, its notes not freed here
    fn update(t: &mut Track, mix: &mut TrackMix) {
        if mix.synth != t.mix.synth {
            t.inst.set_synth(&mix.synth);
        }
        if mix.sound != t.mix.sound {
            t.inst.set_sound(&mix.sound);
        }
        if mix.fm != t.mix.fm {
            t.inst.set_fm(&mix.fm);
        }
        if (mix.mute && !t.mix.mute) || mix.notes.len() < t.mix.notes.len() {
            // Muted, or notes taken away: let go of what sounds, so nothing hangs
            for (key, _) in t.sounding.drain(..) {
                t.inst.note_off(key);
            }
        }
        let chain = mix.chain.take();
        std::mem::swap(&mut t.mix, mix);
        if let Some(mut chain) = chain {
            chain.adopt(&mut t.chain);
            mix.chain = Some(std::mem::replace(&mut t.chain, chain));
        }
        t.chain.set(&t.mix.effects);
    }

    /// The song's notes that start in [b0, b1), and those that end there
    fn schedule(&mut self, b0: f64, b1: f64) {
        let any_solo = self.tracks.iter().any(|t| t.mix.solo);
        for t in self.tracks.iter_mut() {
            let mut i = 0;
            while i < t.sounding.len() {
                if t.sounding[i].1 <= b1 {
                    let (key, _) = t.sounding.swap_remove(i);
                    t.inst.note_off(key);
                } else {
                    i += 1;
                }
            }
            if t.mix.mute || (any_solo && !t.mix.solo) {
                continue;
            }
            let start = t.mix.notes.partition_point(|n| n.t < b0);
            for n in t.mix.notes[start..].iter().take_while(|n| n.t < b1) {
                if let Some(i) = t.sounding.iter().position(|(k, _)| *k == n.key) {
                    t.sounding.swap_remove(i);
                    t.inst.note_off(n.key);
                }
                t.inst.note_on(n.key, n.vel);
                t.sounding.push((n.key, n.t + n.len.max(0.01)));
            }
        }
    }

    /// A beat in [b0, b1) gets the metronome's click, `before` samples into the block plus how far into [b0, b1) it is
    fn tick(&mut self, b0: f64, b1: f64, before: f64, per_sample: f64) {
        if self.metronome.is_none() {
            return;
        }
        let k = b0.ceil();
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
        if self.beat >= le || self.beat < 0.0 {
            self.beat = ls;
        }
        let b1 = self.beat + beats;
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
    }

    fn chunk(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.advance(n);
        let glide = self.glide;
        let any_solo = self.tracks.iter().any(|t| t.mix.solo);
        let bps = self.tempo / 60.0;
        let (sr, segs) = (self.sr, &self.segs[..self.nsegs]);
        let [tl, tr, rvl, rvr, dll, dlr] = &mut self.scratch;
        for b in [&mut *rvl, &mut *rvr, &mut *dll, &mut *dlr] {
            b[..n].fill(0.0);
        }
        l.fill(0.0);
        r.fill(0.0);
        for (j, t) in self.tracks.iter_mut().enumerate() {
            let mut k = 0;
            while k < t.timed.len() {
                if t.timed[k].1 <= n {
                    let (key, _) = t.timed.swap_remove(k);
                    t.inst.note_off(key);
                } else {
                    t.timed[k].1 -= n;
                    k += 1;
                }
            }
            t.inst.render(&mut tl[..n], &mut tr[..n]);
            // An audio track's clips, where the song is (#5318); muted and soloed as song notes are
            if !t.mix.clips.is_empty() && !t.mix.mute && (!any_solo || t.mix.solo) {
                for &(beat, from, len) in segs {
                    let (a, b) = (&mut tl[from..from + len], &mut tr[from..from + len]);
                    clips::render(&t.mix.clips, beat, bps / sr as f64, bps, sr, a, b);
                }
            }
            if !finite(&tl[..n], &tr[..n]) {
                // A sample that isn't a number would stay in every filter it reaches, the shared reverb's and delay's
                // too, and silence the whole song until it is opened again: this track's block is dropped and the
                // track stopped hard, which clears its state, so it plays again with its next note (#5295)
                tl[..n].fill(0.0);
                tr[..n].fill(0.0);
                t.inst.all_off(true);
                t.sounding.clear();
                t.timed.clear();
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
            // Volume, Pan and the sends glide to a new setting rather than step there, which clicked (#5315)
            let to = mix_glide::targets(&t.mix);
            let settled = t.levels.settled(&to);
            let mut peak = 0f32;
            for i in 0..n {
                let [gl, gr, rv, dl] = if settled { to } else { t.levels.step(&to, glide) };
                let (a, b) = (tl[i] * gl, tr[i] * gr);
                peak = peak.max(a.abs()).max(b.abs());
                l[i] += a;
                r[i] += b;
                rvl[i] += a * rv;
                rvr[i] += b * rv;
                dll[i] += a * dl;
                dlr[i] += b * dl;
            }
            // Its meter, after volume and pan (the sends' room and echo are the master's); one writer, so a load
            // and a store keep the highest until the control side swaps it out
            if let Some(m) = self.shared.meters.get(j) {
                m.id.store(t.mix.id, Ordering::Relaxed);
                let old = f32::from_bits(m.peak.load(Ordering::Relaxed));
                if peak > old {
                    m.peak.store(peak.to_bits(), Ordering::Relaxed);
                }
            }
        }
        // The delay's echoes go into the reverb too, so they sit in the same room
        self.delay.process(&mut dll[..n], &mut dlr[..n]);
        // The same for the shared effects, should one ever go wrong by itself: cleared, the song plays on dry
        if !finite(&dll[..n], &dlr[..n]) {
            self.delay.clear();
            dll[..n].fill(0.0);
            dlr[..n].fill(0.0);
        }
        for i in 0..n {
            rvl[i] += dll[i] * 0.3;
            rvr[i] += dlr[i] * 0.3;
        }
        self.reverb.process(&mut rvl[..n], &mut rvr[..n]);
        if !finite(&rvl[..n], &rvr[..n]) {
            self.reverb.clear();
            rvl[..n].fill(0.0);
            rvr[..n].fill(0.0);
        }
        for i in 0..n {
            l[i] += dll[i] + rvl[i];
            r[i] += dlr[i] + rvr[i];
        }
        // The click dry, over the effects (none of its own in the reverb), then the limiter over it all
        if let Some(volume) = self.metronome {
            self.click.render(l, r, volume);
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
            let beat = if self.beat >= le || self.beat < 0.0 { ls } else { self.beat };
            let bps = if self.playing { self.tempo / 60.0 } else { 0.0 };
            if !self.playing {
                self.heard_from = 0;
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
            for i in done..done + n {
                peak = peak.max(l[i].abs()).max(r[i].abs());
            }
            done += n;
        }
        self.shared.beat.store(self.beat.to_bits(), Ordering::Relaxed);
        self.shared.playing.store(self.playing, Ordering::Relaxed);
        // The places past the last track hold none (taken away): their meters are left out
        for m in self.shared.meters.iter().skip(self.tracks.len()) {
            m.id.store(0, Ordering::Relaxed);
        }
        let old = f32::from_bits(self.shared.peak.load(Ordering::Relaxed));
        self.shared.peak.store(old.max(peak).to_bits(), Ordering::Relaxed);
    }
}
