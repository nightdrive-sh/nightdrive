// The sound itself, owned by the audio thread (or by an export's render loop): the tracks' instruments, the transport
// that plays their notes on time, the mix and the shared effects. The control side (control.rs) changes it only
// through Cmd messages, read at the start of each block, so nothing here ever waits on a lock.
use crate::fx::{self, Delay, Reverb};
use crate::instrument::Instrument;
use crate::project::{DelayParams, Note, ReverbParams, SynthParams};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::mpsc::Receiver;
use std::sync::Arc;

/// Notes start and stop on these boundaries: 32 samples is under a millisecond, which no one hears, and lets the
/// instruments render in blocks
const CHUNK: usize = 32;
/// The tempos the engine plays: a song outside them plays at the nearest (render.rs exports it so too)
pub const TEMPO_MIN: f64 = 20.0;
pub const TEMPO_MAX: f64 = 400.0;

/// A track's mix and notes: everything about it but the instrument object
#[derive(Clone)]
pub struct TrackMix {
    pub id: u32,
    pub volume: f32,
    pub pan: f32,
    pub reverb: f32,
    pub delay: f32,
    pub mute: bool,
    pub solo: bool,
    pub synth: SynthParams,
    /// Sorted by start
    pub notes: Vec<Note>,
}

pub struct Global {
    pub tempo: f64,
    pub loop_start: f64,
    pub loop_end: f64,
    pub reverb: ReverbParams,
    pub delay: DelayParams,
}

pub enum Cmd {
    /// The whole list of tracks, in order; an instrument None keeps the one the track with that id has
    Tracks(Vec<(TrackMix, Option<Box<dyn Instrument>>)>),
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
}

/// What the control side reads back: the play position and a level meter
#[derive(Default)]
pub struct Shared {
    pub beat: AtomicU64,
    pub playing: AtomicBool,
    pub peak: AtomicU32,
}

struct Track {
    mix: TrackMix,
    inst: Box<dyn Instrument>,
    /// Song notes sounding now, with the beat they end at
    sounding: Vec<(u8, f64)>,
    /// Notes from outside with a duration: key and samples left
    timed: Vec<(u8, usize)>,
}

pub struct Engine {
    sr: f32,
    rx: Receiver<Cmd>,
    shared: Arc<Shared>,
    tracks: Vec<Track>,
    tempo: f64,
    loop_range: (f64, f64),
    beat: f64,
    playing: bool,
    reverb: Reverb,
    delay: Delay,
    scratch: [[f32; CHUNK]; 6],
}

impl Engine {
    pub fn new(sr: f32, rx: Receiver<Cmd>, shared: Arc<Shared>) -> Self {
        Engine {
            sr,
            rx,
            shared,
            tracks: Vec::new(),
            tempo: 110.0,
            loop_range: (0.0, 32.0),
            beat: 0.0,
            playing: false,
            reverb: Reverb::new(sr),
            delay: Delay::new(sr),
            scratch: [[0.0; CHUNK]; 6],
        }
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
            Cmd::Tracks(list) => {
                let mut old = std::mem::take(&mut self.tracks);
                for (mix, inst) in list {
                    let prev = old.iter().position(|t| t.mix.id == mix.id).map(|i| old.swap_remove(i));
                    let track = match (prev, inst) {
                        (Some(mut t), None) => {
                            Self::update(&mut t, mix);
                            t
                        }
                        (_, Some(mut inst)) => {
                            inst.set_synth(&mix.synth);
                            Track { mix, inst, sounding: Vec::with_capacity(64), timed: Vec::with_capacity(16) }
                        }
                        // The control side always sends an instrument for a track that's new here
                        (None, None) => continue,
                    };
                    self.tracks.push(track);
                }
            }
            Cmd::Track(mix, inst) => {
                if let Some(t) = self.find(mix.id) {
                    if let Some(mut inst) = inst {
                        inst.set_synth(&mix.synth);
                        t.inst = inst;
                        t.sounding.clear();
                        t.timed.clear();
                    }
                    Self::update(t, *mix);
                }
            }
            Cmd::Global(g) => {
                self.tempo = g.tempo.clamp(TEMPO_MIN, TEMPO_MAX);
                self.loop_range = (g.loop_start, g.loop_end.max(g.loop_start + 0.25));
                self.reverb.set(&g.reverb);
                self.delay.set(&g.delay, self.tempo);
            }
            Cmd::Play(from) => {
                self.release_song_notes();
                self.beat = from.max(0.0);
                self.playing = true;
            }
            Cmd::Stop => {
                // Stop while stopped is the panic button: everything silent at once, the echoes too
                let hard = !self.playing;
                self.playing = false;
                self.release_song_notes();
                for t in self.tracks.iter_mut() {
                    t.inst.all_off(hard);
                    t.timed.clear();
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
        }
    }

    fn update(t: &mut Track, mix: TrackMix) {
        if mix.synth != t.mix.synth {
            t.inst.set_synth(&mix.synth);
        }
        if (mix.mute && !t.mix.mute) || mix.notes.len() < t.mix.notes.len() {
            // Muted, or notes taken away: let go of what sounds, so nothing hangs
            for (key, _) in t.sounding.drain(..) {
                t.inst.note_off(key);
            }
        }
        t.mix = mix;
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

    fn advance(&mut self, frames: usize) {
        if !self.playing {
            return;
        }
        let beats = frames as f64 * self.tempo / 60.0 / self.sr as f64;
        let (ls, le) = self.loop_range;
        if self.beat >= le || self.beat < 0.0 {
            self.beat = ls;
        }
        let b1 = self.beat + beats;
        if b1 >= le {
            self.schedule(self.beat, le);
            self.release_song_notes();
            self.beat = ls + (b1 - le);
            self.schedule(ls, self.beat);
        } else {
            self.schedule(self.beat, b1);
            self.beat = b1;
        }
    }

    fn chunk(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        self.advance(n);
        let [tl, tr, rvl, rvr, dll, dlr] = &mut self.scratch;
        for b in [&mut *rvl, &mut *rvr, &mut *dll, &mut *dlr] {
            b[..n].fill(0.0);
        }
        l.fill(0.0);
        r.fill(0.0);
        for t in self.tracks.iter_mut() {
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
            // Mute and solo act in schedule(): a muted track's song notes never start, while what is played on it
            // live (a MIDI key, a note drawn) still sounds
            let g = t.mix.volume.clamp(0.0, 1.5).powi(2);
            let (pl, pr) = crate::dsp::pan_gains(t.mix.pan);
            let (gl, gr) = (g * pl * std::f32::consts::SQRT_2, g * pr * std::f32::consts::SQRT_2);
            for i in 0..n {
                let (a, b) = (tl[i] * gl, tr[i] * gr);
                l[i] += a;
                r[i] += b;
                rvl[i] += a * t.mix.reverb;
                rvr[i] += b * t.mix.reverb;
                dll[i] += a * t.mix.delay;
                dlr[i] += b * t.mix.delay;
            }
        }
        // The delay's echoes go into the reverb too, so they sit in the same room
        self.delay.process(&mut dll[..n], &mut dlr[..n]);
        for i in 0..n {
            rvl[i] += dll[i] * 0.3;
            rvr[i] += dlr[i] * 0.3;
        }
        self.reverb.process(&mut rvl[..n], &mut rvr[..n]);
        for i in 0..n {
            l[i] = fx::limit(l[i] + dll[i] + rvl[i]);
            r[i] = fx::limit(r[i] + dlr[i] + rvr[i]);
        }
    }

    pub fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        while let Ok(cmd) = self.rx.try_recv() {
            self.apply(cmd);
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
        let old = f32::from_bits(self.shared.peak.load(Ordering::Relaxed));
        self.shared.peak.store(old.max(peak).to_bits(), Ordering::Relaxed);
    }
}
