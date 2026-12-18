import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?, kit/KeySheet.qml). shell.qml, ArticleView.qml, BookView.qml, PdfView.qml and
// Library.qml do what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Front page", keys: [
            ["← →  h l", "The story at the left, right; at the edge, the page before, after"],
            Shared.like("move", "↑ ↓  j k", "The story above, below; in the list, before, after"),
            ["PgUp  PgDn  Space", "Turn the page"],
            ["Tab  ⇧Tab", "The stories in order, page after page"],
            Shared.like("ends", "Home", "The first page"),
            ["⇧F  ⇧L", "Front page or list"],
            Shared.like("open", "⏎", "Read it, in the whole window"),
            ["→  l  Tab", "In the list: to the story beside it, to turn its pages (⇧Tab back)"],
            Shared.like("open", "o", "Open in the browser"),
            ["s", "Save, or no longer"],
            ["a", "Read later, or no longer (a right click: both)"],
            Shared.like("rename", "r  F2", "Rename the feed (a right click on it: both)"),
            Shared.like("delete", "d  Del", "Remove the feed, after asking")] },
        { title: "Article", keys: [
            ["← →  Space", "Turn the page; ← on the first, back to the list"],
            Shared.like("move", "↑ ↓  j k", "The page before, after"),
            Shared.like("ends", "Home  End", "First, last page"),
            ["[  ]", "Story before, after"],
            ["s", "Save"],
            ["a", "Read later"],
            Shared.like("open", "o", "Open in the browser"),
            Shared.like("copy", "⌘C", "Copy the text selected with the mouse"),
            Shared.like(["close", "back"], "Esc  h", "Back to the front page")] },
        { title: "Books and magazines", keys: [
            ["← →  Space", "Turn the page (← on the first, back to the shelf); on the shelf, the book before, after"],
            Shared.like("open", "⏎  l", "Open the book or magazine where it was left"),
            ["[  ]", "Chapter before, after"],
            ["t", "Contents"],
            ["z", "A magazine's page bigger, and back"],
            Shared.like(["close", "back"], "Esc  h", "Back to the shelf")] },
        { title: "Window", keys: [
            Shared.like("new", "n  ⌘N", "Add a feed"),
            Shared.like("paste", "⌘V", "Add the feed whose address is copied"),
            Shared.like("views", "1–9", "A row of the sidebar"),
            ["Ctrl ↑ ↓", "The sidebar's row before, after"],
            ["⌘R", "Fetch the feeds, look in the library again"],
            ["⌘+  ⌘−", "Text size"],
            ["⌘,", "Feeds"],
            ["⌘B", "Hide or show the sidebar"],
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
