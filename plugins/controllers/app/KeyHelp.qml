import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml's AppKeys does what they say: change a
// key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "The device", keys: [
            Shared.line("move", "The control above, below"),
            Shared.like(["back", "open"], "← →  h l", "The control beside it (from the left edge, the devices)"),
            Shared.line("ends"),
            Shared.like("open", "⏎  o", "Its actions: type to search"),
            Shared.line("search", "Search its actions"),
            Shared.line("delete", "No action"),
            Shared.line("undo")] },
        { title: "Its actions", keys: [
            Shared.like("move", "↑ ↓", "Move"),
            Shared.like("open", "⏎", "Give it this one"),
            Shared.line("close", "Back to the device")] },
        { title: "Devices", keys: [
            Shared.line("panes", "To the devices, and back"),
            Shared.line("views", "The device by its place"),
            Shared.line("stepView", "The device before, after"),
            Shared.line("sidebar", "Show or hide the devices"),
            Shared.line("reload", "Read the levels and Home Assistant again")] },
        Shared.group("Window", ["help", "quit"])
    ]
}
