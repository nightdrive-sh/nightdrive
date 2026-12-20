// What the control side and the audio thread pass each other (engine.rs): the commands, the trash that comes back to
// be dropped off the audio thread, the channel's two ends, and what the audio thread shares for reading (the play
// position, the meters, the clock a take's timing goes by). Its own file so engine.rs holds only the sound.
use crate::clock::Clock;
use crate::engine::{Global, MasterMix, Track, TrackMix};
use crate::instrument::Instrument;
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64};
use std::sync::mpsc::{self, Receiver, SyncSender};

/// Messages waiting for the audio thread, which reads them every few milliseconds. Bounded, as an unbounded channel
/// frees its blocks on the reader's side; a full one means the audio thread has stopped.
const CMD_ROOM: usize = 1024;
/// Each message leaves at most two pieces of trash
const TRASH_ROOM: usize = 2 * CMD_ROOM + 64;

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
    /// The master's effects (#5382)
    Master(Box<MasterMix>),
    Play(f64),
    /// Recording's count-in (#5378): plays from `from` (before the song's start too, as negative beats, where only the
    /// clicks sound), the metronome clicking whether on or not until `to`, where recording begins
    CountIn {
        from: f64,
        to: f64,
    },
    Stop,
    Locate(f64),
    /// A note played from outside the song: a MIDI key, a note drawn, a synth knob turned. With a duration (in
    /// seconds) it stops by itself. A note with its own effect (`fx`, its group's id; 0: none) plays on the group's
    /// instrument, through that effect as in the song (#5373); a group the track lacks plays on its own.
    NoteOn {
        track: u32,
        key: u8,
        vel: u8,
        secs: Option<f32>,
        fx: u32,
    },
    NoteOff {
        track: u32,
        key: u8,
    },
    /// A keyboard's mod wheel (CC 1), 0–1, to the track it plays (#5364)
    Wheel {
        track: u32,
        value: f32,
    },
    /// A keyboard's pitch wheel, in semitones (±2), to the track it plays (#5372)
    Bend {
        track: u32,
        semis: f32,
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
    Master(Box<MasterMix>),
}

/// The two ends the control side holds
pub struct ControlEnds {
    pub tx: SyncSender<Cmd>,
    pub trash: Receiver<Trash>,
}

/// The two ends the engine holds
pub struct EngineEnds {
    pub(crate) rx: Receiver<Cmd>,
    pub(crate) trash: SyncSender<Trash>,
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
    /// A count-in is under way (#5378): the song plays, nothing records yet
    pub counting: AtomicBool,
    pub peak: AtomicU32,
    pub meters: [Meter; METERS],
    pub clock: Clock,
}
