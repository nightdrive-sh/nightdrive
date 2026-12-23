import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). shell.qml's AppKeys does what they say: change a
// key there, and its line here. ⌘J stays free for Chat's Claude, to come.
QtObject {
    readonly property var groups: [
        { title: "Channels and people", keys: [
            Shared.line("move", "Previous, next: each opens as you go"),
            Shared.line("ends"),
            Shared.line("views", "A row by its place"),
            Shared.line("stepView", "The one before, after, from the field too"),
            Shared.line("panes", "To the field, or the search open, and back"),
            Shared.line("goto", "Go to a channel or person: type a few letters, ⏎"),
            Shared.like("open", "l  o  ⏎", "Write in it"),
            Shared.like("search", "/", "Find a channel"),
            Shared.like("search", "⌘F", "Search the messages of the channel or person open, all of them"),
            Shared.line("new", "Find a channel to join"),
            Shared.like("delete", "d  Del  ⌘⌫", "Leave the channel, close the conversation (⌘Z: back)"),
            ["w", "Users: show, hide"],
            ["PgUp  PgDn", "Scroll the conversation"],
            ["⌘End", "The conversation's latest line; End too while writing nothing"],
            ["{Click a name}", "Its menu: message, mention; in a channel you run, operator, voice, remove"],
            ["{Click the channel's name}", "Its details: the topic; in one you run, edit it, searches, invite"]] },
        { title: "Writing", keys: [
            Shared.like("open", "⏎", "Send"),
            ["⇧⏎", "A new line"],
            Shared.line("close", "Back to the channels"),
            ["/help", "These keys"]] },
        // The commands, for those who know them (#5192): one line each in plain words; the menus do the same (#5205)
        { title: "Commands", keys: [
            ["/me {words}", "Say what you do: “/me waves” shows “otso waves”"],
            ["/msg {name} {words}", "A message to that person alone"],
            ["/join {#channel}", "Join a channel"],
            ["/part", "Leave the channel"],
            ["/topic {words}", "Change the channel's topic"],
            ["/op  /deop {name}", "Make someone an operator, or no longer"],
            ["/voice  /devoice {name}", "Let someone speak where only some may, or no longer"],
            ["/kick {name} {reason}", "Remove someone from the channel"],
            ["/invite {name}", "Invite someone to the channel"],
            ["/mode {+s or -s}", "The channel's modes: +s hides it from searches"],
            ["/quote {IRC line}", "Anything else, sent as it is"],
            ["//{words}", "A line that begins with /"]] },
        { title: "Search the messages", keys: [
            Shared.like("move", "↑ ↓", "Pick"),
            Shared.like("open", "⏎", "Show it in the conversation, highlighted"),
            Shared.line("close", "Back; in the conversation, Esc takes it back to its end")] },
        { title: "Find a channel", keys: [
            Shared.like("move", "↑ ↓", "Pick"),
            Shared.like("open", "⏎", "Join it, or open it if you're in; a new name starts a channel"),
            Shared.like("delete", "d", "Other networks: remove a server you added"),
            Shared.line("close", "Back")] },
        Shared.group("Window", ["help", "quit"])
    ]
}
