import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?, kit/KeySheet.qml). shell.qml does what they say: change a key there, and its
// line here.
QtObject {
    readonly property var groups: [
        { title: "Moving", keys: [
            Shared.like("move", "↑ ↓  j k", "Scroll"),
            ["Space  PgDn", "The next page"],
            ["⇧Space  PgUp", "This page's top, or the one before"],
            Shared.line("ends", "The first page, the last"),
            ["0–9 {then} ⏎", "Go to that page"],
            ["⌘L", "Type a page to go to"]] },
        { title: "Zoom", keys: [
            ["⌘+  ⌘−", "Larger, smaller (or pinch, or Ctrl and the wheel)"],
            ["⌘0", "Fit again, as picked"],
            ["z", "Fit the width, or the whole page"]] },
        Shared.group("Window", ["help", "quit"])
    ]
}
