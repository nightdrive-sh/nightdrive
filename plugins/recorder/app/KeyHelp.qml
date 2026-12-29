import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Recording", keys: [
            ["Space", "Record, pause, go on"],
            ["⏎", "Save into ~/Recordings"],
            Shared.line("new", "New: save, and start the next one"),
            ["m", "Microphone (not in the middle of a piece: pause first)"],
            ["Tab  ⇧Tab", "While recording: the recordings, or back to the strip"]] },
        { title: "Recordings", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends", "The newest, the oldest"),
            Shared.like("open", "⏎  l", "Not recording: open it (narrow window: its own page)"),
            Shared.like(["close", "back"], "Esc  h", "Narrow window: back to the list")] },
        { title: "Marking", keys: [
            Shared.like("select", "s", "Mark the recording and go on (Ctrl-click)"),
            Shared.like("select", "⇧↑ ⇧↓  ⇧K ⇧J", "Mark on the way (⇧-click: up to it)"),
            Shared.like("select", "⌘A", "Mark every recording"),
            Shared.like("delete", "d  e", "Trash or export all the marked ones"),
            Shared.line("close", "Let them go")] },
        { title: "The picked recording", keys: [
            ["p", "Play, pause"],
            ["← →", "Back, on five seconds"],
            Shared.line("rename"),
            ["e", "Export: MP3, M4A, FLAC, Opus (marked: each of them)"],
            Shared.like("open", "o", "Show in Files"),
            ["t", "Transcribe, or stop transcribing"],
            Shared.line("delete", "To the trash (marked: all of them)"),
            Shared.line("undo", "Undo a rename or the trash")] },
        { title: "Window", keys: [
            Shared.line("settings", "Settings: folder, transcription quality and language"),
            Shared.line("help"),
            Shared.line("quit", "Quit (a recording goes on: the top bar's icon)")] }
    ]
}
