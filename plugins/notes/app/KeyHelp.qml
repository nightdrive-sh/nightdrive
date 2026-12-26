import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). NoteKeys.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Notes", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends", "The newest, the oldest"),
            Shared.line("back", "To the folders and tags: j k pick, l → ⏎ back"),
            Shared.line("panes", "To the folders and tags, and back"),
            Shared.line("goto", "Go to a folder, a tag or a note: a few letters of its name, ⏎"),
            Shared.line("views", "All notes, a folder or tag, by its place in the sidebar"),
            Shared.line("stepView", "The folder or tag before, after"),
            Shared.line("search", "Search the titles and text (Esc: every note)"),
            Shared.like("open", "⏎  l  o  e", "Write: the keyboard into the note (a click in it too)"),
            Shared.line("new", "New note: its title on the first line, then write"),
            Shared.line("newFolder", "New folder, in the folder picked"),
            Shared.line("rename", "Rename (or click the title): Enter saves"),
            Shared.line("delete", "Move to the trash, or the marked ones (⌘Z puts them back)"),
            ["m", "Move to a folder, or the marked ones (or drag onto one)"],
            Shared.like("select", "s  ⇧↑ ⇧↓  ⇧J ⇧K  ⌘A", "Mark: this one, on the way, all (Esc lets go)"),
            ["Ctrl-click  ⇧-click", "Mark one; the notes up to it"],
            Shared.like(["cut", "paste"], "x  v", "Cut the note or the marked ones; v (p) in another folder moves them there"),
            ["f", "Folders and tags, as h"],
            Shared.like("delete", "d  Del  ⌘⌫", "In the folders: remove an empty one"),
            ["⇧⏎", "Open in Apostrophe"],
            ["Space  ⇧Space", "Scroll the note"],
            Shared.line("sidebar", "Show or hide the sidebars"),
            ["{Right click a folder}", "Whether Claude uses it without asking"],
            ["{⌘ Click a #tag}", "Its notes"],
            ["{⌘ Click a link}", "Open it"],
            ["{Click a box}", "Tick or untick the task"],
            Shared.like("open", "⏎  l  o  →", "Narrow window: the note picked"),
            Shared.line("close", "Narrow window: the notes")] },
        { title: "Writing", keys: [
            Shared.line("close", "The keyboard back to the list (these keys above)"),
            ["⌘S", "Save now (it saves by itself); changed elsewhere: keep mine"],
            ["⏎", "In a list: the next item; on an empty one, the list ends"],
            ["Tab  ⇧Tab", "Nest a list item under the one above, and back"],
            ["⌘B  ⌘I", "Bold, italic (again: no longer)"],
            ["⌘K", "Link to a copied address; on a link, its address changed, or the link gone"],
            ["Ctrl+1 … 6  Ctrl+0", "Heading of that level; plain text"],
            ["⌘⇧M", "Show the Markdown as it is, and back"],
            Shared.like("copy", "⌘C", "Copy, as Markdown"),
            ["{Select text}", "A bar over it: heading, bold, italic, code, link, lists, quote"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "Undo, redo")] },
        { title: "Claude", keys: [
            Shared.line("claude", "Claude beside the note: into its field; again, hide it"),
            ["⏎", "Send (⇧⏎ a new line), about the open note, or what is selected in it"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "In the empty field or the list: take back its last change, make it again"),
            ["{Click a note's name}", "Open it"],
            Shared.line("close", "The keyboard back to the list")] },
        Shared.group("Window", ["help", "quit"])
    ]
}
