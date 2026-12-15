import QtQuick

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). Studio.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Drawing", keys: [
            ["Click, drag", "Draw a note: drag right for longer, up or down for another note"],
            ["Drag a note", "Move it; its right end: longer or shorter"],
            ["⇧ drag", "Paint a note on every step (on drums, any drag)"],
            ["Right drag", "Erase what it passes (a double click erases one)"],
            ["Scroll  ⇧ scroll", "Up and down, left and right"],
            ["Ctrl scroll  + −", "Zoom"],
            ["1 2 3 4", "Grid: 1/4, 1/8, 1/16, 1/32"]] },
        { title: "Playing", keys: [
            ["Space", "Play from the marker, or stop (twice: silence everything)"],
            ["Home", "Marker to the start"],
            ["R", "Record the MIDI keyboard into the track, from the marker"],
            ["L", "Take the loop away (drag on the bar numbers for one)"]] },
        { title: "Tracks", keys: [
            ["↑ ↓  j k", "Pick a track"],
            ["M  S", "Mute, solo"],
            ["⌘D", "Duplicate the track"],
            ["⌘⌫", "Delete the track"]] },
        { title: "Song", keys: [
            ["⌘Z  ⌘⇧Z", "Undo, redo"],
            ["⌘N", "New song"],
            ["⌘O", "Songs"],
            ["⌘E", "Export as WAV"],
            ["⌘,", "Name, length, tempo, reverb, delay"],
            ["?", "These keys"],
            ["⌘Q", "Quit"]] }
    ]
}
