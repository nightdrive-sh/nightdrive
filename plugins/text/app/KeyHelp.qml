import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (Ctrl+?, kit/KeySheet.qml: ? alone is a character to type here). shell.qml does
// what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Files", keys: [
            ["⌘O", "Open files"],
            Shared.like("new", "⌘N", "New untitled file: where it goes is asked on ⌘S"),
            Shared.like("new", "n", "With no file open: a new file"),
            ["⌘S", "Save; changed elsewhere: keep mine"],
            ["⇧⌘W", "Close the file (asks if it isn't saved)"],
            ["Ctrl Tab  Ctrl ⇧Tab", "The next, the previous open file"],
            Shared.line("sidebar", "Show or hide the open files")] },
        { title: "Text", keys: [
            Shared.like("search", "⌘F", "Find: ⏎ next, ⇧⏎ previous, Esc back"),
            ["⌘G  ⇧⌘G", "Find the next, the previous"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "Undo, redo"),
            Shared.like("select", "⌘A", "Select all")] },
        { title: "Window", keys: [
            ["Ctrl ?", "These keys"],
            Shared.like("help", "?", "With no file open: these keys"),
            Shared.line("quit", "Quit (asks about what isn't saved)")] }
    ]
}
