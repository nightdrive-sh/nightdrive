import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Messages", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends", "The newest, the oldest"),
            Shared.line("search", "Search the titles, text and senders (Esc: every message)"),
            ["a", "Archive (in the archive: back to the inbox); ⌘Z undoes"],
            ["u", "Mark read or unread"],
            ["⇧U", "Mark every message shown read"],
            Shared.like("delete", "d  Del  ⌫  ⌘⌫", "Delete for good, after asking"),
            ["⌥1 … ⌥8", "Press the message's button (a command asks first)"],
            ["⇧S", "Go to the session that left it"],
            ["t", "Open its task"],
            ["⇧T", "Make a task of it in Tasks (made: open that task)"],
            ["i", "Its first picture over the window (← → the others)"],
            ["p", "Play or pause its sound file (one at a time)"],
            ["← →", "Play the sound before or after: compare a few quickly"],
            ["Space  ⇧Space", "Scroll the message"]] },
        { title: "Selecting", keys: [
            Shared.like("select", "s", "Select and go on: j k keep what is selected"),
            Shared.like("select", "⇧↑ ⇧↓", "Select from the open message (⇧-click, Ctrl-click)"),
            Shared.like("select", "⌘A", "Select every message: a, u and d act on them all"),
            Shared.line("close", "Only one again")] },
        { title: "Views", keys: [
            Shared.line("views", "Inbox, Unread, Archive"),
            Shared.line("stepView", "Previous, next"),
            Shared.line("back", "To the sidebar (j k pick; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar", "Show or hide the sidebars")] },
        { title: "Window", keys: [
            Shared.like("open", "⏎  o  l  →", "Narrow window: open the message"),
            Shared.like(["close", "back"], "Esc  ←  h", "Narrow window: the messages"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
