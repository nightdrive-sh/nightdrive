import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?, kit/KeySheet.qml). ReaderKeys.qml and the pages it names
// (FrontKeys.qml, ArticleView.qml …) do what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Front page", keys: [
            ["← →  h l", "The story at the left, right; at the edge, the page before, after; ← on the first page, the sidebar"],
            Shared.like("move", "↑ ↓  j k", "The story above, below; at the top, bottom, the page before, after; in the list, before, after"),
            Shared.like("back", "h  ←", "In the list: to the sidebar"),
            ["PgUp  PgDn  Space", "Turn the page"],
            Shared.line("ends", "The first story, the last"),
            ["⇧F  ⇧L", "Front page or list"],
            Shared.like("open", "⏎", "Read it, in the whole window"),
            ["→  l", "In the list: to the story beside it, to scroll it (← back)"],
            Shared.like("open", "o", "Open in the browser"),
            ["s", "Save, or no longer"],
            ["a", "Read later, or no longer (a right click: both)"],
            Shared.like("rename", "r  F2", "Rename the feed (a right click on it: both)"),
            Shared.line("delete", "Remove the feed, after asking"),
            Shared.like("close", "Esc", "Back to the Feeds page, when the feed was opened there")] },
        { title: "Sidebar", keys: [
            Shared.line("goto", "Go to a feed, those under More too: a few letters of its name, ⏎"),
            Shared.like("move", "↑ ↓  j k", "The row above, below, its page beside it at once"),
            Shared.line("ends", "First, last row"),
            Shared.like("open", "→  l  ⏎", "Back to the page (Esc and Tab too)"),
            Shared.like("rename", "r  F2", "Rename the feed"),
            Shared.line("delete", "Remove the feed, after asking")] },
        { title: "Feeds page", keys: [
            Shared.like("move", "↑ ↓  j k", "The feed above, below"),
            Shared.line("ends", "First, last feed"),
            Shared.like("open", "l  o  →  ⏎", "Its stories (Esc comes back)"),
            Shared.like("back", "h  ←", "Back to what was open before"),
            Shared.line("select", "Mark feeds; Ctrl-click too, ⇧-click from the picked one"),
            Shared.line("delete", "Remove the marked feeds, or this one, after asking"),
            Shared.line("rename", "Rename the feed"),
            Shared.like("new", "n  +", "Add a feed")] },
        { title: "Article", keys: [
            ["← →  Space", "Turn the page; ← on the first, back to the list"],
            Shared.like("move", "↑ ↓  j k", "The page before, after"),
            Shared.line("ends", "First, last page"),
            ["[  ]", "Story before, after"],
            ["s", "Save"],
            ["a", "Read later"],
            Shared.like("open", "o", "Open in the browser"),
            Shared.like("copy", "⌘C", "Copy the text selected with the mouse"),
            Shared.like(["close", "back"], "Esc  h", "Back to the front page")] },
        { title: "Books and magazines", keys: [
            ["← →  Space", "Turn the page (← on the first, back to the shelf); on the shelf, the book before, after"],
            Shared.like("back", "h  ←", "On the shelf: to the sidebar (← from the first book)"),
            Shared.like("open", "⏎  l", "Open the book or magazine where it was left"),
            Shared.line("ends", "First, last page; on the shelf, the first, last book"),
            ["[  ]", "Chapter before, after"],
            ["t", "Contents"],
            ["z", "A magazine's page bigger, and back"],
            Shared.like(["close", "back"], "Esc  h", "Back to the shelf")] },
        { title: "Window", keys: [
            Shared.line("panes", "Between the sidebar and the page, an article or a book too"),
            Shared.like("new", "n  ⌘N", "Add a feed"),
            Shared.like("paste", "⌘V", "Add the feed whose address is copied"),
            Shared.like("views", "1–9", "A row of the sidebar"),
            Shared.line("stepView"),
            Shared.line("reload", "Fetch the feeds, look in the library again"),
            ["⌘+  ⌘−", "Text size"],
            Shared.line("settings", "Feeds: every feed, on a page of their own"),
            Shared.line("sidebar"),
            ["Mouse back, forward", "Back as Esc, forward to where it came from"],
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
