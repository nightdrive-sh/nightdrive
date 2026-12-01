import QtQuick

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here. Writing's keys are the kit's Markdown editor's, as in Notes.
QtObject {
    readonly property var groups: [
        { title: "The tree", keys: [
            ["↑ ↓  j k", "Move, opening each file"],
            ["⏎  e  Esc", "Write in it"],
            ["n  ⌘N", "New file after it (in a folder: in it)"],
            ["⇧N  a  ⇧⌘N", "New file under it (a dialogue under its scene)"],
            ["F2  r", "Rename"],
            ["⌥↑ ⌥↓", "Move up, down"],
            ["⌥→  Tab", "Move under the one above"],
            ["⌥←  ⇧Tab", "Move out from under"],
            ["Del  ⌘⌫", "Move to the trash (⌘Z puts it back)"],
            ["s  ⌘O", "Another story, or a new one"],
            ["{Right click}", "What can be done to it"]] },
        { title: "Writing", keys: [
            ["Esc", "To the tree"],
            ["⌘S", "Save now (it saves by itself); changed elsewhere: keep mine"],
            ["⏎", "In a list: the next item; on an empty one, the list ends"],
            ["Tab  ⇧Tab", "Nest a list item under the one above, and back"],
            ["⌘B  ⌘I", "Bold, italic (again: no longer)"],
            ["⌘K", "Link: the selection its text, a copied address its target"],
            ["{Select text}", "A bar over it: heading, bold, italic, code, link, lists, quote"],
            ["⌘Z  ⇧⌘Z", "Undo, redo"]] },
        { title: "Window", keys: [
            ["⌘\\", "Show or hide the tree"],
            ["?", "These keys"],
            ["⌘Q", "Quit"]] }
    ]
}
