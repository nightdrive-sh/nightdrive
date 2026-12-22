import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?, kit/KeySheet.qml). ViewerWindow.qml does what they say: change a key there, and
// its line here.
QtObject {
    readonly property var groups: [
        { title: "Moving", keys: [
            Shared.like("move", "↑ ↓  j k", "Scroll"),
            ["Space  PgDn", "The next page"],
            ["⇧Space  PgUp", "This page's top, or the one before"],
            Shared.line("ends", "The first page, the last"),
            Shared.like(["views", "open"], "1–9 {then} ⏎", "Go to that page"),
            ["⌘L", "Type a page to go to"],
            Shared.like("sidebar", "⌘B  ⇧F", "Show or hide the sidebar: the pages small, the contents")] },
        { title: "Text", keys: [
            Shared.line("search", "Search the text"),
            ["⏎  ⇧⏎", "In the search: the next match, the one before"],
            ["n  ⇧N", "The next match, the one before"],
            Shared.like("close", "Esc", "Let the selection go, then close the search"),
            Shared.like("select", "⌘A", "Select the page's text (or drag over it)"),
            Shared.line("copy", "Copy the selected text")] },
        { title: "Zoom", keys: [
            ["⌘+  ⌘−", "Larger, smaller (or pinch, or Ctrl and the wheel)"],
            ["⌘0", "Fit again, as picked"],
            ["z", "Fit the width, or the whole page"]] },
        { title: "File", keys: [
            ["⌘P", "Print: the printer, copies, pages, two-sided"],
            ["⌘S  ⇧⌘S", "Save a copy (a PDF from Mail is a temporary file)"]] },
        // Each file has a window of its own (#5452): ⌘W (the desktop's) closes one, ⌘Q every one
        { title: "Window", keys: [Shared.line("help", "These keys"), ["⌘W", "Close this window"],
                                  Shared.line("quit", "Quit: every window")] }
    ]
}
