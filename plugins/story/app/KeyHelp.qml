import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here. Writing's keys are the kit's Markdown editor's, as in Notes.
QtObject {
    readonly property var groups: [
        { title: "The tree", keys: [
            Shared.line("move", "Move, opening each file"),
            Shared.like("stepView", "Ctrl ↑ ↓", "The same: the file before, after"),
            Shared.line("ends"),
            Shared.line("goto", "Go to a file, or another story: a few letters of its name, ⏎"),
            Shared.line("views", "The tree's rows, by their place"),
            Shared.like(["back", "open"], "← →  h l", "Fold a group, unfold it (←: to its group)"),
            Shared.like("open", "⏎  o  e  Esc", "Write in it (a group: a text of its own)"),
            Shared.line("panes", "Write in it (Esc comes back: in the text Tab nests a list item)"),
            Shared.line("new", "New file after it (a day after a day)"),
            Shared.like("newFolder", "⇧N  a  ⌘⇧N", "New file in it (a file in a day); a file gets a group"),
            Shared.line("rename"),
            ["⌥↑ ⌥↓", "Move up, down"],
            ["⌥→", "Move into the one above"],
            ["⌥←", "Move out of its group"],
            Shared.like("delete", "d  Del  ⌘⌫", "Move to the trash (⌘Z puts it back)"),
            ["s  ⌘O", "Another story, or a new one"],
            ["c", "To Claude's field (its question, when it asks one)"],
            ["{Click a group's glyph}", "Fold it, unfold it"],
            ["{Right click}", "What can be done to it"]] },
        { title: "Writing", keys: [
            Shared.line("close", "To the tree"),
            ["⌘S", "Save now (it saves by itself); changed elsewhere: keep mine"],
            ["⏎", "In a list: the next item; on an empty one, the list ends"],
            ["Tab  ⇧Tab", "Nest a list item under the one above, and back"],
            ["⌘B  ⌘I", "Bold, italic (again: no longer)"],
            ["⌘K", "Link to a copied address; on a link, its address changed, or the link gone"],
            ["Ctrl+1 … 6  Ctrl+0", "Heading of that level; plain text"],
            ["⌘⇧M", "Show the Markdown as it is, and back"],
            ["{Select text}", "A bar over it: heading, bold, italic, code, link, lists, quote"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "Undo, redo")] },
        { title: "Claude's drafts", keys: [
            ["⌥⏎", "In a draft's line: accept it as your text"],
            Shared.like("delete", "⌥⌫  ⌘⌫", "In a draft's line: reject it"),
            ["⇧⌥⏎  ⇧⌥⌫", "Accept the whole draft, reject it"],
            ["{Click its id in Claude's reply}", "To the draft"]] },
        { title: "Claude", keys: [
            ["⏎", "Send (⇧⏎ a new line)"],
            Shared.like("move", "↑", "In the empty field: change your message still queued"),
            Shared.line("close", "To the tree"),
            Shared.line("claude", "Into Claude's field; again, hide Claude"),
            ["⌘End {in the field}", "The conversation to its newest line (or its round ↓)"]] },
        { title: "Window", keys: [
            Shared.like("sidebar", "⌘B  ⌘\\", "Show or hide the tree (narrow: in Claude's or the text's place; while writing ⌘B is bold)"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}
