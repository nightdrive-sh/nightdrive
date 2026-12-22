import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Access", keys: [
            Shared.line("move", "Move between the areas"),
            Shared.line("ends"),
            ["← →  h l", "Read, Modify, Delete, the area's details"],
            Shared.like("open", "o  ⏎  Space", "Choose (or the details, on More ›)"),
            ["1  2  3", "Allow, Ask, No"],
            ["i", "The area's details"]] },
        { title: "An area's details", keys: [
            Shared.like("move", "↑ ↓  j k  Space", "Pick one of its choices, turn it on or off"),
            Shared.like(["open", "close", "back"], "⏎  Esc  h  ←", "Back to the areas")] },
        { title: "Level", keys: [
            ["⌘1  ⌘2  ⌘3", "Strict, Normal, Open"]] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.like(["close", "quit"], "Esc  ⌘Q", "Close")] }
    ]
}
