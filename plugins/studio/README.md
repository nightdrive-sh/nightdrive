# Studio

Make music by drawing it. Pick a track, draw notes on it with the pencil and hear each one as you draw. Play them on Studio's own synth, its FM synth, three drum machines or a hundred recorded instruments, each track through effects of its own (EQ, compressor, drive, chorus, delay and more) and all of them in one room.

**A preview.** It isn't installed by itself: install it from Launcher › System › Install › Plugins (tagged PREVIEW), which builds its engine from source (Rust, a minute or so) and puts Studio among the apps. `nightdrive update` builds the engine again when it changed, and `nightstudio install` does it by hand.

## Using it

| Keys | |
| --- | --- |
| `?` | Studio's keys |
| Click, drag | Draw a note: drag right for a longer one, up or down for another pitch |
| Drag a note | Move it. Drag its right end to make it longer or shorter |
| ⇧ drag | Paint a note on every step. On a drum track any drag does |
| Right drag | Erase what it passes. A double click erases one note |
| Ctrl drag, middle drag | Select the notes in a box. Ctrl click or middle click selects a note or takes it out, ⌘A selects every note on the track, `Esc` or a click on the empty grid lets them go |
| Selected notes | Drag one to move them all. ← → move them a grid step, ↑ ↓ a step in the scale, ⇧↑ ⇧↓ an octave. `Delete` or ⌫ deletes them, ⌘C ⌘V copy and paste at the marker, ⌘D duplicates them right after themselves |
| Ctrl scroll, `+` `−` | Zoom, as the − + buttons in the grid's bottom-right corner do. The keys and buttons keep the playhead in place, or the view's middle |
| `1`–`4` | Grid: 1/4, 1/8, 1/16, 1/32 (the grid's menu at the bar's left has the triplets too) |
| `Space` | Play from the marker, or stop. Stopping twice silences everything |
| `Enter` | Play from the start, or from the loop's start when there is a loop, playing or not |
| `r` | Record the MIDI keyboard into the track |
| `c` | Metronome on or off. Scroll over its button for its volume |
| ↑ ↓ | Pick a track (with no notes selected). `m` mutes it, `s` solos it |
| `e` | The picked track's effects, or its sound (the bottom panel's Sound and Effects at its left) |
| Right click a track | Its menu: mute, solo, rename, duplicate, move up or down, delete |
| ⌘Z ⌘⇧Z | Undo, redo |
| `n` ⌘N, ⌘O | New song, your songs |
| In your songs (⌘O) | ↑ ↓ or `j` `k` pick one, `Enter` opens it, `r` or F2 renames it, ⌘D duplicates it, `d`, `Delete` or ⌘⌫ moves it to the trash (⌘Z or Undo: back). A right click gives the same |
| ⌘E | Export as WAV |
| ⌘, | The song's name (renames its file and WAV, as Rename in ⌘O), Revert, length, tempo, reverb and delay |

- **A scale** (the menu beside the grid's) makes the roll show only its notes, so every row you draw on fits. All notes shows every key, as a piano does.
- **The synth** has a pad instead of a wall of knobs. Drag the dot from dark to bright and from a short pluck to a long pad, and pick a preset to start from. Wave, Length, Width, Motion, Bite, Sub, Resonance and Glide then shape the sound, with the octave and mono under them. They are knobs, as are the mix's volume, pan and reverb and delay sends: drag up or down (⇧ for fine steps), scroll, or click on the arc; a double click puts one back. The presets are a short list left of the pad that scrolls. Vary, under the knobs, nudges the knobs a little, for something close to what you have. The picture in the pad shows a note's sound as you turn the controls.
- **The FM synth** (Add a track › FM) makes electric pianos, bells, FM basses, brass and organs, with the same pad and knobs as the synth: drag from soft to metallic (Tone) and from struck to swelling, and start from a preset (E-piano, Bell, Bass, Brass, Pluck, Organ, Mallet, Glass pad). Bell turns its harmonics bell-like, Bite hardens the attack, and Length, Width and Motion are the synth's, with Glide, the octave and mono beside them.
- **Drum tracks** play the 808, 909 and Lo-fi machines, which Studio makes itself, or the SoundFont's recorded kits. **Instrument tracks** play the SoundFont's 128 General MIDI instruments: piano, bass, strings, brass, organ and more. Their list shows the picked one's family; its name on top (‹ Piano) goes back to the sixteen families. Six knobs beside it make one your own: Brightness and Resonance (a filter that follows the notes played, so Dark stays heard: turn Brightness down first), Attack and Release (each note's swell and fade, Release on top of the instrument's own), Drive and Tune (a semitone either way). At their defaults the instrument plays as recorded.
- **Effects** (the bottom panel's Effects, or `e`) are the track's own, in a chain its sound goes through before the mix: EQ (Low, Mid, Focus, High), Compressor (Amount, Punch, Release, Mix), Drive (warm saturation to fuzz: Drive, Tone, Character, Mix), Chorus, Phaser, Flanger, Filter (with Motion, a slow sweep), Bitcrusher, and a Delay (Time in the tempo's note values, Feedback, Tone, Spread, Mix) and Reverb (Size, Decay, Tone, Mix) of its own. **+ Effect** adds one at its first preset; each has a few presets to start from (Drive: Warm, Tape, Crunch, Fuzz), and its knobs show their value (dB, Hz, ms) over them as you turn them. Its dot switches it off, ↑ ↓ move it in the chain. **Chains** in the same menu put a few that go together in place of the track's (Punchy drums, Lo-fi drums, Wide pad, Dub echo, Old radio). The mix's Reverb and Delay knobs still send to the song's shared room and echo, which every track sits in together. A MIDI keyboard's knobs don't turn effects yet.
- **The ruler** over the roll puts the marker where you click. Drag on it to set a loop, and `l` removes the loop.
- **A MIDI keyboard** (an Akai MPK Mini or LPK25, say) plays the picked track as soon as it is plugged in, on whatever channel it sends. A keyboard with pads (Akai MPK, MPD and LPD, Launchkey, MiniLab, nanoPAD) plays the first drum track with them, and its eight knobs turn the synth's controls (the five on screen left to right, then Dark–Bright, Pluck–Pad and Sub) or the FM synth's in the same places (then Soft–Metallic, Struck–Swell and Glide), or an instrument track's six (CC 70–77 from any keyboard, 1–8 only from an MPK Mini mk2, so a mod wheel leaves the synth alone). A knob picks up: one whose position isn't the value on screen changes nothing until you turn it to that value, and meanwhile a faint ring on the knob (a line on the pad) shows where it is. Program changes are ignored. `r` records what you play, snapped to the grid.
- **The metronome** (its button beside Record, or `c`) clicks on each beat while the song plays or records, higher on each bar's first. It is never in an export. On or off and its volume are Studio's settings, not the song's, the same on every machine.
- **A Novation Launchkey MK3** is put in its DAW mode while Studio is open, and back as it was when Studio closes: there is nothing to set on the keyboard. Play plays or stops, Stop stops, Loop (or ⇧ Play) plays from the start or the loop's start, Record records, Track ◀ ▶ pick the track before or after, Click (⇧ and its button on the 25 and 37) turns the metronome on or off, its eight knobs turn the picked track's, and its pads play the drums in either the Drum or the Session layout. The pads glow in the theme's accent and light up as they are hit or the drum track plays them; ▶ beside them plays or stops, and is green while playing and pulses red while recording (Play and Record have no lights). The other buttons do nothing here.
- Songs are saved as you go, in Music › Studio. **Revert** in the song's settings (⌘,) takes it back to how it was when you opened it, as one step that ⌘Z undoes; once another song is opened, that way back is gone. Export writes a WAV file beside them, and `nightstudio render SONG.studio OUT.wav` does the same without the window (`nightstudio bench` measures how fast the engine plays a song: [engine/docs/performance.md](engine/docs/performance.md)). In your songs (⌘O), Duplicate makes "NAME copy" beside the song and leaves the open one open; Move to Trash takes its WAV along, and on the open song opens the newest one left (or a new one). Demo song writes the song Studio starts with again, under a free name.
- **The recorded instruments** come from a General MIDI SoundFont: Fedora's FluidR3, which the installer puts in. For better ones, click **Download 31 MB** under an instrument track's knobs: it fetches [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) (free for any music you make, private or commercial; its licence is saved beside it), checks it, and the song plays on with it at once. Your own `.sf2` works the same: put it in `~/.local/share/nightdrive/studio/soundfonts/` (the first by name wins) and restart Studio. `.sf3` files can't be read.

Needs: Rust, ALSA and a General MIDI SoundFont, which the installer puts in. A MIDI keyboard is optional
