import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Entries", keys: [
            Shared.line("move", "Move (stops following)"),
            Shared.line("ends", "The oldest, the newest (End and ⇧G follow again)"),
            Shared.line("open", "Open or fold its stack trace"),
            Shared.line("search", "Filter by words (Esc: all of them again)"),
            ["e", "The least level shown: All, Info, Warnings, Errors"],
            ["f", "Follow what comes, or stop where it is"],
            Shared.line("copy", "Copy the entry with its trace"),
            ["⇧C", "Send it to Claude (as ⌘⌃C: pick the session)"],
            ["Space  ⇧Space", "Page down, up"],
            Shared.like("close", "Esc", "Fold the trace, or let go of the entry")] },
        { title: "Sources", keys: [
            Shared.line("views", "All your units, System, Signals, then the files"),
            Shared.like("back", "h ←  Tab", "To the sidebar (j k open; l ⏎ → back)"),
            Shared.line("new", "Add a log file (or a glob)"),
            Shared.like("delete", "d  Del", "Take out a file you added (⌘Z puts it back)"),
            ["⌘R", "Read the source again"],
            ["⌘B", "Show or hide the sidebar"]] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
