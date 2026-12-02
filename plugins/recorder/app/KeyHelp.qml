import QtQuick

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Recording", keys: [
            ["Space", "Record, pause, go on"],
            ["⏎", "Save into ~/Recordings"],
            ["n", "New: save, and start the next one"],
            ["m", "Microphone (not in the middle of a piece: pause first)"],
            ["Tab", "While recording: the recordings, or back to the strip"]] },
        { title: "Recordings", keys: [
            ["↑ ↓  j k", "Move"],
            ["gg ⇧G  Home End", "The newest, the oldest"],
            ["⏎", "Not recording: open it (narrow window: its own page)"],
            ["Esc", "Narrow window: back to the list"]] },
        { title: "Marking", keys: [
            ["s  v", "Mark the recording and go on (Ctrl-click)"],
            ["⇧↑ ⇧↓  ⇧K ⇧J", "Mark on the way (⇧-click: up to it)"],
            ["⌘A", "Mark every recording"],
            ["d  e", "Trash or export all the marked ones"],
            ["Esc", "Let them go"]] },
        { title: "The picked recording", keys: [
            ["p", "Play, pause"],
            ["← →", "Back, on five seconds"],
            ["r  F2", "Rename"],
            ["e", "Export: MP3, M4A, FLAC, Opus (marked: each of them)"],
            ["o", "Show in Files"],
            ["t", "Transcribe, or stop transcribing"],
            ["d  ⌘⌫  Del", "To the trash (marked: all of them)"],
            ["⌘Z", "Undo a rename or the trash"]] },
        { title: "Window", keys: [
            ["⌘,", "Settings: folder, transcription model and language"],
            ["?", "These keys"],
            ["⌘Q", "Quit (a recording goes on: the top bar's icon)"]] }
    ]
}
