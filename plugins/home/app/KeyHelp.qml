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
            Shared.like("open", "→  l  ⏎", "To its lights"),
            Shared.line("newFolder", "New room"),
            Shared.line("rename", "Rename the room"),
            Shared.like("delete", "d  ⌘⌫", "Remove the room from Home (not from Home Assistant)"),
            ["a", "All the room's lights on, or off"],
            ["⌘B", "Show or hide the rooms"]] },
        { title: "Lights", keys: [
            Shared.like(["move", "ends"], "j k  gg ⇧G  Home End", "Move, first, last"),
            ["⏎  Space", "Turn the light on or off"],
            ["←  →", "Dim or brighten it, 10 % a step"],
            ["⇧←  ⇧→", "Its lowest or full brightness"],
            Shared.like(["back", "close"], "h  Esc", "Back to the rooms"),
            Shared.line("new", "Add a light from Home Assistant"),
            Shared.line("rename", "Its name in Home (empty: Home Assistant's)"),
            Shared.like("delete", "d  ⌘⌫", "Take it out of the room (⌘Z puts it back)"),
            ["⌘↑  ⌘↓", "Move it up or down the room"],
            ["a", "All the room's lights on, or off"]] },
        Shared.group("Window", ["undo", "help", "quit"])
    ]
}
