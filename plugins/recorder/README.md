# Recorder

You talk, Recorder records. Pause and go on whenever you like, and it is still one recording; close the window and it keeps going. When you are done, you get the text too, written offline on your own computer.

![Recorder: the microphone's level and Record, the recordings, and one with its transcript](recorder.jpg)

## The window

Its launcher row opens it, and Launcher › Settings › Apps › App shortcuts gives it a Hyper key of your own ([App shortcuts](../../docs/desktop.md#app-shortcuts)); Hyper R is Reader's. It shows the recordings, newest first, under the microphone's level and Record. While it records, the window is a low strip (the time, the level, the microphone, Pause, Save, New) and grows back once saved; `Tab` shows the recordings meanwhile, and again the strip. When it isn't recording, the level listens to the microphone only while the window has the keyboard.

Recordings are saved in `~/Recordings` (Settings › Save recordings in), each as one WAV (48 kHz mono), however often it was paused.

| Key | What it does |
| --- | --- |
| Space | Record, pause, go on |
| ⏎ | Save; not recording, open the picked recording (`l` too; `h` or `Esc` back, in a narrow window) |
| ↑ ↓ or `j` `k` | Move in the recordings; `gg` ⇧G (Home End) the newest, the oldest |
| `s`, ⇧↑ ⇧↓ (⇧K ⇧J), ⌘A | Mark the recording and go on; mark on the way; mark every one. Ctrl-click marks one, ⇧-click up to it, `Esc` or a click on the list's free space lets go. `d` and `e` then take all the marked ones |
| `n` or ⌘N | New: save, and start the next one at once |
| `m` | The microphone to record from (remembered; not in the middle of a piece: pause first) |
| `p`, ← → | Play or pause the picked recording; back or on five seconds |
| `r` or F2 | Rename it, with its transcript and exports |
| `e` | Export it beside the WAV: MP3 (128 kbps), M4A (AAC), FLAC or Opus; marked ones each beside their own WAV, in the format picked |
| `o` | Show it in Files |
| `t` | Transcribe it, or stop transcribing (the transcript before it stays) |
| ⌘, | Settings (also the quality's name over the transcript): the folder, automatic transcription, its quality and the spoken language |
| `d`, `Delete` or ⌘⌫ | To the trash; ⌘Z puts it back (and undoes a rename) |
| `?` | Every key |
| Mouse back, or two fingers to the left on the touchpad | Narrow window: back to the recordings |

A Bluetooth headset (AirPods and the like) is in the microphone list even while it only plays: recording from it switches it to its headset mode, where music sounds poorer, until the recording is saved.

After a restart, an update or a crash Recorder opens on the same recording, paused where it was. Closed by you it opens on the newest one.

## Transcripts

A saved recording is transcribed at once (Settings › Transcribe new recordings automatically), offline with Voxtype's models, into `NAME.txt` beside it: a paragraph for
each minute or so, cut where you paused, each with its time (`[01:30]`); a click on the time plays it from there. It
runs in the background with the window closed, one recording at a time, and goes through your own corrections as
dictation does (`~/.config/voxtype/post-process`, [Your own corrections](../../docs/dictation.md#your-own-corrections)).

| Transcription quality | Its model |
| --- | --- |
| Fast (default) | Parakeet int8 (`voxtype-onnx`): an hour in a few minutes; it finds the language itself and can't be told it |
| Better | Whisper medium (`voxtype`): almost as accurate as Best, in about two thirds of the recording's length |
| Best | Whisper large-v3-turbo (`voxtype`): about as long as the recording takes (M2 Max CPU) |

Better and Best take the spoken language from Settings: Finnish, English, or detected automatically, which is slower and
may guess wrong.

All three are Voxtype's, installed by hand as for [Dictation](../../docs/dictation.md); Settings says when one is missing, and
`recorder models` with the command that downloads it:

```sh
voxtype-onnx setup --download --model parakeet-tdt-0.6b-v3-int8   # Fast
voxtype setup --download --model medium                           # Better
voxtype setup --download --model large-v3-turbo                   # Best
```

While a recording is made or paused, the top bar shows a sound wave and the time: a click pauses or goes on, a right click saves, a middle click opens the window.

A saved recording sends `recording.done` on the signal bus ([docs/signals.md](../../docs/signals.md)): `path`, `name`, `seconds`, `transcribing` while its transcript is made, and `from` (`computer`, or `phone` for one recorded in Companion). `recording.started` and `recording.paused` follow the recording as it is made, and `recording.transcribed` comes when its transcript is written (`transcript`: the .txt). So a rule can act on them: `nightdrive rules add recording.transcribed --claude 'Summarise the recording {name}'`, or ask Claude for it in a sentence.

## On your other computers

With [Nightdrive Hub](../../docs/hub.md#recorder) joined, the recordings and their transcripts sync between your
computers: one saved here is in the window there after the next sync, and a transcript made later follows it. A long
recording goes in pieces, and one cut off goes on where it was. One being made, and exports, stay on their computer.

## From your phone

[Companion](../../docs/companion.md)'s Recorder records on the phone or iPad (Nightdrive's iOS app), with the screen
locked too. A saved recording comes here through the Hub, or with no Hub straight from the phone while Companion is on,
and is taken in as one of your recordings, named by its day, time and device (*2026-12-20 09.14 iPhone 3f2a*): converted to
Recorder's WAV and transcribed when *Transcribe new recordings automatically* is on. The transcript goes back to the phone. Taking it in
needs `ffmpeg` (`sudo dnf install ffmpeg-free`); one that couldn't be is tried again at the next sync, or with
`recorder import` (by itself every 15 minutes while one waits). With the Hub, one of your computers with Recorder takes
it in, the first to claim it there; the others leave it to that one. A recording of more than about two hours doesn't
go through the Hub yet.

## With Claude

In Settings › Claude › Access, the Recorder row lets Claude list your recordings and read their transcripts (on the Normal level it asks each time, as for notes), and transcribe one or rename it, with Undo in the notification. Claude doesn't record, play or delete.

## In a terminal

| Command | What it does |
| --- | --- |
| `recorder record` | Start recording, from the default microphone (`--mic NODE`: a PipeWire source by its node name; `--name NAME`), or go on after a pause |
| `recorder pause` | Pause |
| `recorder toggle` | Record, pause or go on: one key for all three |
| `recorder save` | End the recording and save it as `NAME.wav` (`--name NAME`); a new recording is named by its day and time |
| `recorder new` | Save, and start the next recording at once |
| `recorder status` | What is being recorded and for how long |
| `recorder list`, `recorder info NAME` | The recordings, newest first; one recording |
| `recorder transcript NAME` | Its transcript's text |
| `recorder rename NAME NEW` | A new name for the recording, its transcript and exports |
| `recorder trash NAME` | The recording and its files to the trash, where Files puts them back |
| `recorder export NAME FORMAT` | A copy beside it as `mp3`, `m4a`, `flac` or `opus`; made again if there is one |
| `recorder show NAME` | The recording in Files |
| `recorder transcribe NAME` | Transcribe it in the background (`--wait`: here, with its progress; `--cancel NAME`: stop it) |
| `recorder transcriptions` | Those under way, and those that failed |
| `recorder import` | Take in the recordings from the phone that wait (the Hub's sync does it by itself) |
| `recorder models` | The transcription models, and what each still needs |
| `recorder headsets` | The Bluetooth headsets to record from: `--mic` takes their card (`bluez_card.…`) |
| `recorder config [KEY VALUE]` | The settings: `folder`, `mic` (a node name, empty for the default), `model` (`parakeet`, `medium`, `whisper`: Fast, Better, Best), `language` (`auto`, `fi`, `en`), `transcribe_on_save` |

Each takes `--json`; after `--` every word is a name (`recorder trash -- -x`). A saved name is never overwritten: the new one is `NAME (2)`, and a new name can't begin with `--`. If a recording is cut off (a crash, a power cut), the next `recorder` command saves what it had as `NAME (recovered)`. `RECORDINGS_DIR` points the commands at another folder.

Needs: nothing to set up (PipeWire's `pw-record` and `pactl`, and ffmpeg, which Nightdrive has); for transcripts, Voxtype as for Dictation
