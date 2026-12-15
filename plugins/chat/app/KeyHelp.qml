import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml does what they say: change a key
// there, and its line here. ⌘J stays free for Chat's Claude, to come.
QtObject {
    readonly property var groups: [
        { title: "Channels and people", keys: [
            Shared.line("move", "Previous, next: each opens as you go"),
            Shared.line("ends"),
            Shared.line("views", "A row by its place"),
            Shared.like("open", "l  o  ⏎", "Write in it"),
            Shared.line("search", "Find a channel"),
            Shared.line("new", "Find a channel to join"),
            Shared.like("delete", "d  Del  ⌘⌫", "Leave the channel, close the conversation (⌘Z: back)"),
            ["w", "Users: show, hide"],
            ["PgUp  PgDn", "Scroll the conversation"],
            ["{Click a name}", "Message that person"]] },
        { title: "Writing", keys: [
            Shared.like("open", "⏎", "Send"),
            ["⇧⏎", "A new line"],
            Shared.line("close", "Back to the channels"),
            ["/me {and words}", "Say what you do: “otso waves”"],
            ["/msg {name} {words}", "A message to that person alone"],
            ["/join {#channel}", "Join a channel"],
            ["/topic  /mode  /op  /kick", "A channel's owner: its topic, modes, operators (README › Commands)"],
            ["/quote {IRC line}", "Anything else, sent as it is"]] },
        { title: "Find a channel", keys: [
            Shared.like("move", "↑ ↓", "Pick"),
            Shared.like("open", "⏎", "Join it, or open it if you're in; a new name starts a channel"),
            Shared.like("delete", "d", "Other networks: remove a server you added"),
            Shared.line("close", "Back")] },
        Shared.group("Window", ["help", "quit"])
    ]
}
