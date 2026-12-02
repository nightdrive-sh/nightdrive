import QtQuick

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Notes", keys: [
            ["↑ ↓  j k", "Move"],
            ["gg  ⇧G  Home  End", "The newest, the oldest"],
            ["h  ←", "To the folders and tags: j k pick, l → ⏎ back"],
            ["1 … 9", "All notes, a folder or tag, by its place in the sidebar"],
            ["/  ⌘F", "Search the titles and text (Esc: every note)"],
            ["⏎  e", "Write: the keyboard into the note (a click in it too)"],
            ["n  ⌘N", "New note: its title on the first line, then write"],
            ["⌘⇧N", "New folder, in the folder picked"],
            ["F2  r", "Rename (or click the title): Enter saves"],
            ["d  Del  ⌘⌫", "Move to the trash, or the marked ones (⌘Z puts them back)"],
            ["m", "Move to a folder, or the marked ones (or drag onto one)"],
            ["s  ⇧J ⇧K  ⌘A", "Mark: this one, on the way, all (Esc lets go)"],
            ["{Ctrl Click  ⇧Click}", "Mark one; the notes up to it"],
            ["x  v", "Cut the note or the marked ones; v (p) in another folder moves them there"],
            ["f", "Folders and tags, as h"],
            ["d  Del", "In the folders: remove an empty one"],
            ["⇧⏎", "Open in Apostrophe"],
            ["Space  ⇧Space", "Scroll the note"],
            ["⌘B", "Show or hide the sidebars"],
            ["{⌘ Click a #tag}", "Its notes"],
            ["{⌘ Click a link}", "Open it"],
            ["{Click a box}", "Tick or untick the task"],
            ["Esc", "Narrow window: the notes"]] },
        { title: "Writing", keys: [
            ["Esc", "The keyboard back to the list (these keys above)"],
            ["⌘S", "Save now (it saves by itself); changed elsewhere: keep mine"],
            ["⏎", "In a list: the next item; on an empty one, the list ends"],
            ["Tab  ⇧Tab", "Nest a list item under the one above, and back"],
            ["⌘B  ⌘I", "Bold, italic (again: no longer)"],
            ["⌘K", "Link to a copied address; on a link, its address changed, or the link gone"],
            ["Ctrl+1 … 6  Ctrl+0", "Heading of that level; plain text"],
            ["⌘⇧M", "Show the Markdown as it is, and back"],
            ["⌘C", "Copy, as Markdown"],
            ["{Select text}", "A bar over it: heading, bold, italic, code, link, lists, quote"],
            ["⌘Z  ⇧⌘Z", "Undo, redo"]] },
        { title: "Window", keys: [
            ["?", "These keys"],
            ["⌘Q", "Quit"]] }
    ]
}
