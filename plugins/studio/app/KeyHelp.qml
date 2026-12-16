import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). Studio.qml does what they say: change a key
// there, and its line here. r, l and s are a DAW's (record, loop, solo): kit/SharedKeys.js lists them as exceptions.
QtObject {
    readonly property var groups: [
        { title: "Drawing", keys: [
            ["{Click, drag}", "Draw a note: drag right for longer, up or down for another note"],
            ["{Drag a note}", "Move it; its right end: longer or shorter"],
            ["{⇧ drag}", "Paint a note on every step (on drums, any drag)"],
            ["{Right drag}", "Erase what it passes (a double click erases one)"],
            ["{Scroll, ⇧ scroll}", "Up and down, left and right"],
            ["{Ctrl scroll}  +  −", "Zoom"],
            ["1 2 3 4", "Grid: 1/4, 1/8, 1/16, 1/32"]] },
        { title: "Playing", keys: [
            ["Space", "Play from the marker, or stop (twice: silence everything)"],
            ["⏎", "Play from the start, or the loop's start (as in Logic)"],
            Shared.like("ends", "Home", "Marker to the start"),
            ["r", "Record the MIDI keyboard into the track, from the marker"],
            ["l", "Take the loop away (drag on the bar numbers for one)"]] },
        { title: "Tracks", keys: [
            Shared.line("move", "Pick a track"),
            ["m  s", "Mute, solo"],
            ["{Right click a track}", "Its menu: mute, solo, rename, duplicate, move, delete"],
            ["⌘D", "Duplicate the track"],
            Shared.like("delete", "⌘⌫", "Delete the track (⌘Z: back)")] },
        { title: "Song", keys: [
            Shared.like("undo", "⌘Z  ⌘⇧Z", "Undo, redo"),
            Shared.line("new", "New song"),
            ["⌘O", "Songs"],
            ["⌘E", "Export as WAV"],
            ["⌘,", "Name, length, tempo, reverb, delay"]] },
        Shared.group("Window", ["help", "quit"])
    ]
}
