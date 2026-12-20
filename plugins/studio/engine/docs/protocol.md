# nightstudio-engine serve: the protocol

The window (`app/Engine.qml`) runs `nightstudio-engine serve` as its child process. Each message is one JSON object on one
line: commands go to the engine's stdin, events come from its stdout. The engine's own complaints go to stderr, which the
window logs. When stdin closes (the window has gone), the engine quits.

## The song

A song (a `.studio` file is this as JSON; `src/project.rs` holds the full shape and its defaults):

```json
{ "version": 1, "name": "First song", "tempo": 112, "bars": 8, "beatsPerBar": 4,
  "loopStart": 0, "loopEnd": 0,
  "tracks": [ { "id": 1, "name": "Drums", "kind": "drums", "kit": "808", "program": 0, "synth": { … },
                "volume": 0.8, "pan": 0, "mute": false, "solo": false,
                "notes": [ { "t": 0, "len": 0.25, "key": 36, "vel": 110 } ] } ],
  "effects": [ { "type": "compressor", "on": true, "params": { … } } ] }
```

- Times are in beats from the song's start. Keys are MIDI notes. `loopEnd` 0 means the whole song is the loop.
- `kind` is `synth` (Studio's synth, its controls in `synth`), `drums` (`kit`: `808`, `909`, `lofi`, or `gm:N` for the
  SoundFont's drum kit N), `sampled` (`program`: a General MIDI program, 0–127, its knobs in `sound`) or `fm` (Studio's
  FM synth, its controls in `fm`).
- `synth`, a synth track's controls: the macros, each 0–1 (`wave`, `bright`, `shape`, `length`, `width`, `motion`,
  `bite`, `sub`, `resonance`, `glide`), `octave` (−3 to 3) and `mono`, which `synth_map.rs` turns into the synth's
  numbers; then the rows' knobs (#5364, `synth_rows.rs`), each 0–1 and left out until turned, which set one of those
  numbers outright: `ampRise`, `ampFall`, `ampHold`, `ampTail`, `ampWobble`, `ampSpeed` (Loudness), `cutRest`,
  `cutEdge`, `cutPeak`, `cutRise`, `cutFall`, `cutWobble`, `cutSpeed`, `cutFollow` (Brightness), `pitchBend`,
  `pitchSlide`, `pitchWobble`, `pitchSpeed`, `pitchFade` (Pitch), `toneShift`, `toneOver`, `toneGrit`, `toneNoise`
  (Tone), `widthVoices`, `widthDetune`, `widthSpread`, `widthWobble`, `widthSpeed` (Width); and `velLoud`, `velBright`
  (true: harder playing is louder, brighter) and `wheel` (what the mod wheel does: 0 vibrato, 1 brighter, 2 wider).
  A song without the rows' knobs plays as it did before them, to the bit.
- `fm`, an FM track's controls, each 0–1 but `octave`: `tone` (0.3, soft to metallic), `shape` (0.12, struck to held to
  swelling), `bell` (0, harmonic to bell-like), `length` (0.55), `bite` (0.55, the attack's hardness), `width` (0.35),
  `motion` (0.25, vibrato and tremolo), `glide` (0), `octave` (0, −3 to 3) and `mono` (false). Left out, a key is at
  its default; a song from before it has none and loads as it was.
- `sound`, a sampled track's knobs, each 0–1: `bright` (1, a low-pass after the instrument; 1 leaves it out),
  `resonance` (0), `attack` (0, up to 3 s), `release` (0, up to 5 s added to the instrument's own), `drive` (0) and `tune`
  (0.5; 0 and 1 a semitone flat and sharp). At these defaults the instrument plays exactly as the SoundFont has it, so a
  song from before them (without `sound`) sounds the same. Attack and Release act on each note (a MIDI channel of its own,
  its Expression turned; past 14 notes heard at once a note plays as recorded rather than cut another), the rest on
  the track's whole sound. Resonance is heard only with `bright` under 1. An export's tail is longer by what Release
  adds.
- `effects`, a track's own effects in the order its sound goes through them, before its volume and pan (#5299):
  `[{ "type": "drive", "on": true, "params": { "drive": 0.25, "tone": 0.65, "character": 0, "mix": 1 } }]`. `type` is
  `eq`, `compressor`, `drive`, `chorus`, `phaser`, `flanger`, `filter`, `bitcrusher`, `delay` or `reverb`; each knob is
  0–1, its names in `src/fx_kinds.rs` (and `app/effects.js`, with the presets), one left out at the kind's first preset.
  `on` false (bypassed) leaves the sound exactly as without it. A song from before them has none and is written
  without the key; a type or knob the engine doesn't know is kept as it is, and not played.
- `noteFx`, effects on some of a track's notes (#5367): `[{ "id": 1, "effects": [ … ] }]`, each group's chain as
  `effects` above, and a note's `fx` its group's id (left out, or 0, for none). A group's notes play on an instrument of
  its own, the track's kind, through its chain, and into the track before the track's `effects`, so its reverb or delay
  rings past them; a note naming a group the track lacks plays as one without. A knob of a group sets its chain; groups
  of a new shape (their ids, their effects' kinds or order) are built again, and keep the sound of what they share with
  the old ones. An export's tail is longer by a group's tail. Written without the keys when there are none.
- `kind` `audio` (#5318) is recorded sound: no notes, its `clips` play where they sit, through its effects and mix as any
  track's sound: `[{ "file": "Audio/Song - Voice.wav", "start": 4, "offset": 0.5, "len": 3.2 }]`. `file` is relative to
  the songs' folder (the `dir` the window sends), `start` in beats, `offset` (into the file) and `len` in seconds, so a
  take plays at its own speed whatever the tempo. A file at the output's rate plays its samples as they are; another
  rate is converted as it plays. A clip's edge fades over 2 ms, except where the next clip goes on in the same file
  (a split), so a clip cut in two sounds exactly as it did whole. A clip's `gain` (#5319) is its own level in dB
  (−60 to +24; left out at 0), before the track's effects and Volume; a new one glides there over a few ms, and two
  pieces of a split at different gains each fade their edge. Its `input` (`{node, stereo, channel}`) is the
  window's, sent with `arm`.
- `pieces`, a drum track's kit's own mix (#5431): `[{ "key": 38, "gain": -3, "pan": 0.5 }]`, each piece's Volume in dB
  (−30 to +4) and Pan (−1 left to 1 right), before the track's effects, so an export hears them. Only the pieces turned
  are listed, a key left out (and either value left out) at 0: the kit as it plays without them, to the bit. On a
  SoundFont kit a turned piece plays on a MIDI channel of its own (15 at most; past them a piece plays as the kit has
  it), and every piece of its choke group with it (the hats), which still choke each other.
- `effects` on the song itself (#5382) are the master's, the same as a track's: the whole mix goes through them before the
  limiter, and an export's tail is longer by theirs. They took the place of the shared reverb and delay every track
  sent to: a song from before has `reverb` and `delay` on the song and on each track, which nothing reads any more (it
  plays dry), and the window drops them when it opens the song.
- Keys the engine doesn't know (the window's `scale`) are kept as they are, so a song saved through the engine keeps them.
- `sections` (#5329), the song's frame as the window shows it: `[{ "name": "Verse", "start": 16, "len": 32 }]`, in beats,
  sorted, never overlapping. The window's alone: the engine keeps it as above and never reads it.
- A track's `patterns` and `regions` are the window's linked copies of notes (#5323, `app/regions.js`): its `notes` are
  still every note heard, the copies' included, so the engine plays them as any and never reads the two (kept as above).

## Commands

| Command | What it does |
| --- | --- |
| `{"cmd": "project", "project": SONG}` | The song to play. Instruments are built only for tracks that are new or whose kind, kit or program changed |
| `{"cmd": "track", "track": TRACK}` | One track changed (its notes, mix, synth, sound or effects): cheaper than the whole song, for a control being dragged. A new effect chain is built only when its kinds or order changed. Without `notes` the track keeps the ones it has: a knob's step sends none (nor `patterns` and `regions`), a few hundred bytes rather than kilobytes |
| `{"cmd": "master", "effects": [EFFECT…]}` | The master's effects changed (#5382): cheaper than the whole song, for a knob being turned. A new chain is built only when their kinds or order changed |
| `{"cmd": "play", "from": BEAT}` | Play from a beat. Notes play round the loop until stopped |
| `{"cmd": "play", "from": BEAT, "countIn": BEATS}` | Recording's count-in: play from `BEATS` before `from` (negative beats before the song's start, where only the clicks sound), the metronome clicking until `from` whether it is on or not. A take recording starts exactly on `from`, nothing captured before it kept; `pos`'s `counting` is true until then. `stop` or `locate` ends it |
| `{"cmd": "stop"}` | Stop; the notes fade as if let go. A stop while stopped silences everything at once |
| `{"cmd": "locate", "beat": BEAT}` | Jump while playing |
| `{"cmd": "noteOn", "track": ID, "key": K, "vel": V, "secs": S, "fx": G}` | Play a note on a track now; with `secs` it stops by itself; with `fx` (a note effect group the track has) through that group, as the song plays its notes |
| `{"cmd": "noteOff", "track": ID, "key": K}` | Let it go |
| `{"cmd": "midiTarget", "track": ID, "drums": ID}` | Which track a MIDI keyboard plays (any channel), and which a pad device's pads (its channel 10) play |
| `{"cmd": "surface", "accent": "#rrggbb", "recording": bool, "display": [lines]}` | What a control surface shows that only the window knows: a Launchkey MK3's pads take the accent's nearest palette colour, and its ▶ pulses red while `recording`; a Komplete Kontrol A's Rec is lit while `recording`, and its display shows `display`'s lines (four at most, 21 letters each, in capitals; the block letters █, ▉ … ▏ and ░ draw a bar unbroken, filled, filled to that many eighths from the left, or empty) |
| `{"cmd": "metronome", "on": bool, "volume": V}` | The metronome: a click on each beat while playing, the bar's first higher, at `volume` 0–1 (0.6 if left out). Off at start; an export never has it |
| `{"cmd": "save", "path": P, "project": SONG}` | Write the song (written beside and moved over) |
| `{"cmd": "load", "path": P}` | Read a song: answered by `loaded` |
| `{"cmd": "demo", "path": P}` | Write the demo song there and open it: answered by `loaded` |
| `{"cmd": "songs", "path": DIR}` | The `.studio` files in a folder: answered by `songs` |
| `{"cmd": "export", "path": P, "project": SONG}` | Render the song (once through, with the effects' tails) to a 16-bit WAV, on a thread of its own: answered by `exported` |
| `{"cmd": "soundfont"}` | Look for the SoundFont again (one downloaded into Studio's folder): answered by `soundfont`, after which the window sends the project, building every track's instrument anew with it |
| `{"cmd": "stats"}` | The audio thread's numbers: answered by `stats` |
| `"dir": DIR` on any command | The songs' folder, which audio clips' files are found in (`inputs` at start carries it) |
| `{"cmd": "inputs"}` | The sources to record from: answered by `inputs` |
| `{"cmd": "arm", "track": ID, "input": {"node", "stereo", "channel"}}` | Open the input for track ID (one at a time; `track` null closes it): a PipeWire source by its node name (`""` the default), mono from `channel` (from 1) or stereo from its first two, at the output's rate. Answered by `armed` |
| `{"cmd": "record", "path": P}` | A take on the armed track into a new WAV at P (" 2", " 3"… before `.wav` if taken): it begins with the first sample captured while the song plays. Answered by `recording` |
| `{"cmd": "recordStop"}` | The take ends and its file is made whole: answered by `recorded` |
| `{"cmd": "peaks", "path": FILE}` | A WAV's waveform (FILE as a clip has it): answered by `peaks` |
| `{"cmd": "quit"}` | Quit |

## Events

| Event | When |
| --- | --- |
| `{"ev": "ready", "protocol", "audio": {"ok", "device" or "error"}, "sampleRate", "soundfont", "soundfontPath", "soundfontOwn", "kits": [{id, name}], "drumRows": [{key, name}], "drumKeys": {key: row key}, "programs": [128 names]}` | At start. `protocol` is this protocol's version (below). `drumKeys` gives each key the kits play the row whose piece it sounds as (43 → 45, Low tom): the window records drum notes and opens songs' on those keys. `soundfont` is its name, `soundfontPath` its file as found, `soundfontOwn` true for one chosen (`STUDIO_SOUNDFONT` or Studio's folder) rather than the system's. Without a SoundFont both are null, `programs` is empty and the sampled kits are left out |
| `{"ev": "soundfont", "soundfont", "soundfontPath", "soundfontOwn", "kits", "programs"}` | The answer to `soundfont`, as in `ready` |
| `{"ev": "pos", "beat", "playing", "counting", "peak", "levels"}` | ~30 times a second while playing (and once after), and when something sounds. `counting`: a count-in is under way (`beat` may be negative then). `peak` is the loudest sample since the last one; `levels` the same for each track after its volume and pan, by its id (`{"3": 0.42}`), for the first 32 tracks |
| `{"ev": "midi", "type": "on"/"off"/"cc", "ch", "key", "vel", "cc", "value", "track", "beat"}` | A MIDI keyboard's key, pad or knob. Its notes have already been played on `track`, and a mod wheel (CC 1 that isn't one of its knobs) turned there (the synth's `wheel`; a new `midiTarget` and a hard stop put it back to 0); `beat` is where the song was |
| `{"ev": "midi", "type": "bend", "ch", "value", "track"}` | A MIDI keyboard's pitch wheel, `value` 0–16383 (8192 its centre). The engine has already bent `track`'s notes, ±2 semitones at the ends (the synth, the FM synth and SoundFont instruments; a drum kit doesn't bend); a new `midiTarget` and a hard stop put it back to the centre. Not recorded |
| `{"ev": "midi", "type": "mix", "ch", "cc", "value", "knob"}` | One of a control surface's eight knobs (`knob` 0–7) turned while its mix button is held (a Launchkey MK3's Capture MIDI): the window turns the picked track's Volume and Pan with knobs 0–1 |
| `{"ev": "midi", "type": "turn", "knob", "delta", "mix"}` | One of a control surface's eight endless knobs (`knob` 0–7, a Komplete Kontrol A's in the host mode the engine puts it in) turned by `delta`, a share of the control's range (+ clockwise, 0.008 a step): the window moves what the knob turns from its value, without picking up; `mix` with Shift held (the track's Volume and Pan, as `mix`) |
| `{"ev": "midi", "type": "button", "button"}` | A control surface's button (a Launchkey MK3's in the DAW mode, a Komplete Kontrol A's in the host mode the engine puts it in): `play` (play or stop), `stop`, `record` (Shift + Record: from a stop after the count-in), `punch` (Record alone: recording on or off as the song plays on, #5428), `restart`, `prevTrack`, `nextTrack`, `prevEffect`, `nextEffect` (Shift + Track ◀ ▶), `click` (the metronome on or off), `rowUp`, `rowDown` (▲ ▼ by the pads: the synth's row above or below, a drum track's kit), `nextPage`, `prevPage` (▶ by the pads, a Komplete Kontrol A's Shift + ◀ ▶: the bottom panel's next or previous page), `mute`, `solo` (Stop/Solo/Mute, with Capture MIDI held `solo`: the picked track's), `quantize`, `humanize` (Quantise, with Capture MIDI held `humanize`: the picked track's notes, as `q` and ⇧`Q`), `undo`, `redo` (a Komplete Kontrol A's Undo, with Shift `redo`) |
| `{"ev": "midiPorts", "ports": [names]}` | The MIDI inputs connected, when that changes (checked every 2 s) |
| `{"ev": "loaded", "path", "project"}` | A song read |
| `{"ev": "saved", "path"}`, `{"ev": "exported", "path"}` | Done |
| `{"ev": "songs", "songs": [{path, name, modified}]}` | Newest first |
| `{"ev": "stats", "sampleRate", "callbacks", "frames", "avgUs", "worstUs", "load", "over", "errors", "realtime"}` | The answer to `stats`, counted since the output opened: its callbacks, their average time and the longest since the last `stats`, `load` the share of the sound's time spent rendering it, `over` callbacks that took longer than their buffer lasts (each an underrun, heard as a click), `errors` the output's, `realtime` the audio thread's real-time priority (0: normal, rtkit refused or isn't there; -1: not asked yet). Without an output only `sampleRate` |
| `{"ev": "inputs", "inputs": [{node, name, channels, monitor}], "default"}` | The sources, from `pactl` (none without it); `default` is the default source's node |
| `{"ev": "armed", "track", "error"}` | The armed track (null: none), and why the input didn't open, if it didn't |
| `{"ev": "input", "track", "peak", "secs", "start", "path", "error"}` | ~30 times a second while armed: the input's loudest sample since the last, and while a take records its length so far, where it began (once known), its file, and why it can't be written on (a full disk), once it can't |
| `{"ev": "recording", "track", "path"}` | A take began, into `path` |
| `{"ev": "recorded", "track", "path", "start", "len", "channels", "rate", "dropped"}` | A take ended: its first sample belongs at beat `start`, `len` seconds long. `len` 0 (and the file gone) when nothing was recorded: the song never played. `dropped`: frames lost to a disk that fell 20 s behind; `error`: the disk refused it, `len` what was written before |
| `{"ev": "peaks", "path", "secs", "rate", "every", "peaks"}` | A WAV's loudest sample every `every` seconds (10 ms), 0–1; `error` instead when it can't be read |
| `{"ev": "error", "message"}` | Something failed, in words to show |

## When the sound output goes

The engine watches its output: when its callbacks stop for 3 s (10 s for the first: a sink slow to wake) — a sound card
gone, PipeWire restarted — it sends an `error` saying so and exits, and the window starts it again, which opens the
output anew and sends the song back. An engine that started without an output (its `ready` has `audio.ok` false) looks
for one every 5 s and does the same once one opens. An export under way is finished first. The window waits 1.5 s before
starting it again, twice as long after each engine that ended within 30 s of starting, up to a minute (`app/restart.js`). A MIDI input unplugged with keys down lets them go, with their `midi` `off` events, as if they were released.

`STUDIO_AUDIO=null` plays into nothing on a clock of its own instead of a sound card: a test window or a measurement
without sound still plays, its playhead moving. `nightstudio-engine bench --live` uses it.

## Recording

A take lands where it was played: the output says when each buffer it renders will be heard (now plus the latency the
sound card reports) and at which beat; the input says when each block was captured (now less its reported latency);
both on one monotonic clock (`src/clock.rs`). A take's first sample is placed at the beat the speakers were playing as
it was captured, the mean over its first 64 blocks so one late wake-up doesn't move it; nothing captured before the
stretch of the song heard now began (the play, or the loop coming round) starts it, and an overrun is filled with
silence so what follows stays in time. The input's thread never waits on the disk: it pushes into a lock-free ring
(20 s), which a writer thread empties into a 32-bit float WAV, its header written again every 0.5 s, so a crash keeps
all but the last moment. With `STUDIO_AUDIO=null` the input is a test signal: a note on every beat as the null output
plays it, with made-up latencies on both sides (`tests/take.rs` checks a take lands within 3 ms); `STUDIO_INPUT=alsa`
records a real source under the null output instead.

## Its version

`protocol` in `ready` is a number, now 14 (2: a sampled track's `sound`; 3: `soundfont`; 4: the `fm` kind; 5: `surface`; 6: `metronome`; 7: a track's `effects`; 8: audio tracks and recording; 9: `track` without `notes`; 10: the synth's rows, `rowUp` and `rowDown`; 11: a track's `noteFx` and a note's `fx`; 12: `play`'s `countIn`, `pos`'s `counting`; 13: the song's `effects` (the master's) and `master`, no `reverb` and
`delay` sends; 14: a drum track's `pieces`), raised whenever a command or event changes in a way the other side needs
(`PROTOCOL` in `src/serve.rs` and `protocol` in `app/Engine.qml`, together). The window says so when the engine's
differs: an engine built before an update, which `nightstudio install` builds anew. `nightdrive update` rebuilds it by
itself when `engine/` changed (`nightstudio update`, which compares `engine/`'s git tree with the one it was built from).
