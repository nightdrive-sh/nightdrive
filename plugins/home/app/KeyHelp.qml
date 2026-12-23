import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml), in the groups it shows them in. shell.qml does
// what they say (a group there is a room in the code and in home.json, #5126): change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Groups", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.line("views", "The group by its place in the sidebar"),
            Shared.line("stepView", "The group before, after, from its page too"),
            Shared.line("goto", "Go to a group, or something on a page: a few letters of its name, ⏎"),
            Shared.like("open", "→  l  o  ⏎", "To its page"),
            Shared.line("panes", "Between the groups and the page"),
            Shared.line("newFolder", "New group"),
            Shared.line("rename", "Rename the group"),
            Shared.line("delete", "Remove the group from Home (not from Home Assistant)"),
            ["⌥↑  ⌥↓", "Move it up or down, under the next heading too (or drag it)"],
            ["m", "Its icon, its heading, a new section"],
            ["a", "All the group's lights on, or off"],
            Shared.line("sidebar", "Show or hide the groups")] },
        { title: "On a page", keys: [
            Shared.like(["move", "ends"], "j k  gg ⇧G  Home End", "Move, first, last"),
            ["⏎  Space", "Turn on or off, run, lock, close (opening asks first)"],
            ["←  →", "Dim or brighten, colder or warmer, a step down or up; the day before or after in a sensor's bars"],
            ["⇧←  ⇧→", "The lowest, the highest"],
            Shared.like("open", "o  l", "The lights under several as one, a closed section"),
            ["t", "A light's colour and warmth"],
            ["h  l", "The column beside (from the first, the groups)"],
            Shared.like(["back", "close"], "h  Esc", "Back to the groups")] },
        { title: "Among cards", keys: [
            ["← ↑ ↓ →  h j k l", "The card that way (from the left ones, the groups)"],
            ["−  +", "Dim or brighten, a step down or up, a day back or on (in rows too)"],
            ["w", "How wide the tile is: 1–5 cards, the whole section; on a section's name, its column"]] },
        { title: "Changing a page", keys: [
            Shared.line("new", "Add a light, or anything else from Home Assistant"),
            ["m", "What is picked: its look (tile, row, long slider), sections, icons; a right click opens it at the pointer"],
            Shared.line("rename", "Its name in Home (empty: Home Assistant's)"),
            Shared.line("delete", "Take it off the page (⌘Z puts it back)"),
            ["⌥↑  ⌥↓", "Move it, into the next section too; a section out of its column, past the next row"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "Undo, redo: any change of the groups, Claude's too"),
            ["⌥←  ⌥→", "Into the column beside, a section also out of it to a new one; a tile along its line, a chip along its row"],
            ["⌥⇧ and an arrow", "Move the whole section of what is picked"],
            Shared.line("claude", "Arrange the pages with Claude: into its field; again, hide it")] },
        Shared.group("Window", ["help", "quit"])
    ]
}
