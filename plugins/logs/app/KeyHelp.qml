import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here. What c, ⇧C and the menu act on: the marked entries, else the picked one.
QtObject {
    readonly property var groups: [
        { title: "Entries", keys: [
            Shared.line("move", "Move (stops following)"),
            Shared.line("ends", "The oldest, the newest (End and ⇧G follow again)"),
            Shared.line("open", "Open or fold its stack trace (with none picked: pick the newest)"),
            Shared.line("search", "Filter by words (Esc: all of them again)"),
            ["e", "The least level shown: All, Info, Warnings, Errors"],
            ["f", "Follow what comes, or stop where it is"],
            Shared.line("select", "Mark, and on to the next; on the way; all (⇧-click a span, ⌘-click one)"),
            Shared.line("copy", "Copy the entries with their traces"),
            ["⇧C", "Inspect with Claude: Ask Claude explains them at once"],
            ["Menu  ⇧F10", "The entries' menu, as a right click: Inspect with Claude, Copy"],
            ["Space  ⇧Space", "Page down, up"],
            Shared.like("close", "Esc", "Let go of the marks, fold the trace, or let go of the entry")] },
        { title: "Sources", keys: [
            Shared.line("goto", "Go to a source, a folded one too: a few letters of its name, ⏎"),
            Shared.line("views", "All your units, System, Signals, then the files"),
            Shared.line("stepView", "The source before, after"),
            Shared.line("back", "To the sidebar (j k 1–9 open; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("new", "Add a log file (or a glob), or ssh:HOST for another computer's"),
            Shared.line("delete", "Take out a log you added (⌘Z puts it back)"),
            ["a", "Its errors send log.error: a notification, or your rules act on it"],
            Shared.line("reload", "Read the source again"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
