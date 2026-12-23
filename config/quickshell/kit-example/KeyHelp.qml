import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. AppKeys does what they say
QtObject {
    readonly property var groups: [
        { title: "Things", keys: [
            Shared.line("move"),
            Shared.line("ends"),
            Shared.line("open"),
            Shared.line("search", "Search in the box (Esc: all of them again)"),
            Shared.line("select"),
            Shared.line("new", "New thing"),
            Shared.line("rename"),
            Shared.line("delete", "Delete (⌘Z puts it back)"),
            Shared.line("cut"),
            Shared.line("copy"),
            Shared.line("paste", "Paste in this box"),
            Shared.line("undo")] },
        { title: "Boxes", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("goto", "Go to a box: a few letters of its name, ⏎"),
            Shared.line("back", "To the sidebar (j k pick; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("close"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
