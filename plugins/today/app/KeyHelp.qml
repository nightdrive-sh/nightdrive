import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "The day", keys: [
            Shared.line("move", "Previous, next: in Overview, on to the card below"),
            ["← →  h l", "In Overview: the card beside (left of the left ones: the sidebar)"],
            Shared.line("ends"),
            Shared.like("open", "⏎  o", "Open it in its app (an event in Calendar, a task in Tasks…; Show all: the part whole; N more in Mail: Mail); in one part l → too"),
            ["Ctrl D", "Mark the task done"],
            ["t", "Do the task today (a suggestion's, or one due later)"],
            ["w", "Move the task off today: tomorrow, next Monday, in a week, no due"],
            ["r", "Claude suggests again (when Settings has suggestions on)"],
            ["⇧C", "Ask Claude for a review of the day"],
            Shared.line("reload", "Read the day again")] },
        { title: "Views", keys: [
            Shared.line("views", "Overview, then each part"),
            Shared.line("stepView", "The view before, after"),
            Shared.line("back", "To the sidebar (j k pick; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar"),
            Shared.line("settings")] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
