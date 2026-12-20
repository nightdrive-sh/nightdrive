import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). StudioKeys.qml does what they say: change a key
// there, and its line here. r, l and s are a DAW's (record, loop, solo), and with notes selected the arrows move them:
// kit/SharedKeys.js lists them as exceptions.
QtObject {
    readonly property var groups: [
        { title: "Drawing", keys: [
            ["{Click, drag}", "Draw a note: drag right for longer, up or down for another note"],
            ["{Drag a note}", "Move it; its right end: longer or shorter"],
            ["{⌥ click}", "Draw a chord from the scale on the note, selected (drag to move it)"],
            ["{⇧ drag}", "Repeat the note a grid step along its row (hi-hats, a bass line); back takes them off"],
            ["{Scroll on a note}", "Its velocity, 4 a notch (⇧ 1); on a selected one, every selected note's"],
            ["{Right drag}", "Erase what it passes (a double click erases one)"],
            ["{Scroll, ⇧ scroll}", "Up and down, left and right"],
            ["{Ctrl scroll}  +  −", "Zoom"],
            ["0", "Zoom to 4 whole bars, from the playhead's bar (or the view's first)"],
            ["1 2 3 4", "Grid: 1/4, 1/8, 1/16, 1/32"],
            ["q", "Quantize the selected notes (none: the track's) half way to the grid; q again: all the way"],
            ["⇧Q", "Humanize them: starts a few ms off, velocities a little softer or louder (each press, again)"]] },
        { title: "Selected notes", keys: [
            ["{Ctrl drag, middle drag}", "Select the notes in a box"],
            ["{Ctrl click, middle click}", "Select a note, or take it out"],
            Shared.like("select", "⌘A", "Select every note on the track"),
            Shared.like("close", "Esc", "Let them go (or click the empty grid)"),
            ["{Drag one}", "Move them all, on the grid"],
            ["← →", "Move them a grid step"],
            ["↑ ↓", "Move them a step in the scale (on drums, a row)"],
            ["⇧↑ ⇧↓", "Move them an octave"],
            Shared.like("delete", "Del  ⌫", "Delete them"),
            Shared.like("copy", "⌘C", "Copy them"),
            Shared.like("paste", "⌘V", "Paste at the marker, linked: an edit in the notes or any copy is in all. The marker goes on to the next bar after it"),
            ["⌘⌥V", "Paste a copy of their own"],
            ["u", "Unlink their copies: the track's own notes again"],
            ["{Click a copy's tab}", "Select its notes (right click: its menu)"],
            ["⌘D", "Duplicate them right after themselves"],
            ["f", "An effect of their own (the one they share, if they do)"],
            ["{Click a note's effect tile}", "Its effect's tab, its notes selected"]] },
        { title: "Playing", keys: [
            ["Space", "Play from the marker, or stop (twice: silence everything)"],
            ["⏎", "Play from the start, or the loop's start (as in Logic)"],
            Shared.like("ends", "Home", "Marker to the start"),
            ["← →", "Marker a grid step earlier or later, with nothing selected (playing: playback jumps there)"],
            ["⇧← ⇧→  Ctrl ← →", "Marker a bar earlier or later (Ctrl: with notes selected too)"],
            ["r", "Record the MIDI keyboard into the track, and an armed audio track's input, from the marker, after a bar's count-in"],
            Shared.like("close", "Esc", "Stop the count-in, recording nothing"),
            ["c", "Metronome on or off (scroll over its button: volume)"],
            ["{Right click Record or the metronome}", "Count-in: none, 1 bar or 2 bars"],
            ["l", "Take the loop away (drag on the bar numbers for one)"]] },
        { title: "Sections", keys: [
            ["{Click a section}", "Select its notes on the track, the marker at its start"],
            ["{Drag a section}", "Move it with its notes on every track; the others make room"],
            ["{⌥ drag a section}", "Put a copy of it there, every track's notes"],
            ["{Drag its edge}", "Longer or shorter (past the next one, room is made)"],
            ["{Double-click it}", "Rename it"],
            ["{Double-click the empty strip}", "Add a section there"],
            ["{Right click it}", "Loop, Rename, Duplicate, Add Section After, Delete"],
            ["L", "Loop the section the marker is in (again: no loop)"]] },
        { title: "Audio tracks", keys: [
            ["a", "Arm the track: its input on the meter, and r records a take onto it"],
            ["b", "Cut the clip at the playhead (the marker when stopped) in two"],
            ["{⌥ click a clip}", "Cut it there"],
            ["{Drag a clip}", "Move it on the grid (⇧: freely), over what it covers"],
            ["{Drag its dB handle}", "Its own gain (⇧: finer); double-click for 0 dB"],
            ["{Right click a clip}", "Normalize, Gain to 0 dB, Split, Delete"],
            Shared.like("delete", "Del  ⌫", "Delete the picked clip")] },
        { title: "Tracks", keys: [
            Shared.line("move", "Pick a track"),
            ["m  s", "Mute, solo"],
            ["h", "Hide the track from the faint notes behind the others (again: show it)"],
            ["e", "The track's effects, or its sound"],
            ["x", "The Mixer: every track's volume, pan, mute and solo; a drum track's ▸ its kit's pieces"],
            ["{MIDI knobs}", "The sound's knobs (a synth: the picked tile's in reading order, Wave and Shift a waveform a step, Launchkey ▲ ▼: another tile; on drums ▲ ▼ the kit, ▶ by the pads the next page, Stop/Solo/Mute mute, with Capture MIDI solo; Quantise as q, with Capture MIDI as ⇧Q); on Effects the picked effect's (Launchkey ⇧ Track ◀ ▶: another); on the Mixer knobs 1–2 the picked track's Volume and Pan, or a drum kit's picked piece's"],
            ["{Capture MIDI + knobs 1–2}", "On a Launchkey, on any page: the picked track's volume and pan"],
            ["{Komplete Kontrol A}", "Its knobs as above, from the value (endless), ⇧ + knobs 1–2 volume and pan; ◀ ▶ or the 4-way knob the track (turned on Effects: the effect), ⇧ ◀ ▶ the panel's page, Undo, ⇧ Undo redo"],
            ["{Mod wheel}", "A synth's vibrato, brightness or width, as its Playing column says"],
            ["{Pitch wheel}", "Bends the picked track's notes up to 2 semitones (not drums)"],
            ["{Right click a track}", "Its menu: mute, solo, hide, rename, duplicate, move, delete"],
            ["⌘D", "Duplicate the track (with notes selected: the notes)"],
            Shared.like("delete", "⌘⌫", "Delete the track (⌘Z: back)")] },
        { title: "Song", keys: [
            Shared.like("undo", "⌘Z  ⌘⇧Z", "Undo, redo"),
            Shared.line("new", "New song"),
            ["⌘O", "Songs"],
            ["⌘E", "Export as WAV"],
            ["⌘,", "Name, Revert, length, tempo"]] },
        { title: "In Songs (⌘O)", keys: [
            Shared.line("move", "Pick a song"),
            Shared.line("open", "Open it"),
            Shared.line("rename", "Rename it"),
            ["⌘D", "Duplicate it, as NAME copy (not opened)"],
            Shared.line("delete", "Move it and its WAV to the trash (⌘Z: back)"),
            ["{Right click a song}", "Its menu: open, rename, duplicate, move to trash"]] },
        Shared.group("Window", ["help", "quit"])
    ]
}
