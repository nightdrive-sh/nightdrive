import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml), in the groups it shows them in. shell.qml does
// what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Rooms", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.line("views", "The room by its place in the sidebar"),
            Shared.like("open", "→  l  ⏎", "To its page"),
            Shared.line("newFolder", "New room"),
            Shared.line("rename", "Rename the room"),
            Shared.like("delete", "d  ⌘⌫", "Remove the room from Home (not from Home Assistant)"),
            ["⌘↑  ⌘↓", "Move it up or down, under the next heading too (or drag it)"],
            ["m", "Its icon, its heading, a new section"],
            ["a", "All the room's lights on, or off"],
            ["⌘B", "Show or hide the rooms"]] },
        { title: "On a page", keys: [
            Shared.like(["move", "ends"], "j k  gg ⇧G  Home End", "Move, first, last"),
            ["⏎  Space", "Turn on or off, run, lock, close (opening asks first)"],
            ["←  →", "Dim or brighten, colder or warmer, a step down or up"],
            ["⇧←  ⇧→", "The lowest, the highest"],
            Shared.like("open", "o  l", "A group's lights, a closed section"),
            ["t", "A light's colour and warmth"],
            Shared.like(["back", "close"], "h  Esc", "Back to the rooms")] },
        { title: "Among cards", keys: [
            ["← ↑ ↓ →  h j k l", "The card that way (from the left ones, the rooms)"],
            ["−  +", "Dim or brighten, a step down or up (in rows too)"],
            ["w", "How wide the tile is: 1–5 cards, the whole page"]] },
        { title: "Changing a page", keys: [
            Shared.line("new", "Add a light, or anything else from Home Assistant"),
            ["m", "What is picked: its look (tile, row, long slider), sections, icons; a right click opens it at the pointer"],
            Shared.line("rename", "Its name in Home (empty: Home Assistant's)"),
            Shared.like("delete", "d  ⌘⌫", "Take it off the page (⌘Z puts it back)"),
            ["⌘↑  ⌘↓", "Move it, into the next section too"],
            Shared.like("undo", "⌘Z  ⇧⌘Z", "Undo, redo: any change of the rooms, Claude's too"),
            ["⌘J", "Arrange the pages with Claude, or hide it"]] },
        Shared.group("Window", ["help", "quit"])
    ]
}
