import QtQuick
import Quickshell
import qs.kit as Kit
import "kit/SharedKeys.js" as Shared

// An Ask Claude conversation in a window of its own (#4502, AskClaudeWindows opens it): the toast's panel
// (AskClaudePanel) with a conversation of its own, the same Claude session the toast had, so Claude remembers what was
// asked there. Only the conversation and the field: no sidebar, no history, no new chat. Its turns run beside the
// toast's and other windows' (ask-claude --window), with the same tools, Access and cards; a short card of Claude's
// shows in it while the window is in focus (ClaudeConfirm, AskClaudeSession.inlineTarget), else as the full card.
// Its header: Ask Claude's mark (its dots hop while Claude works) and the conversation's name, Claude's own once given
// (ask-claude title), the first request till then. ⌃? shows its keys. Closing it leaves the conversation in the history, which opens it in the toast again.
FloatingWindow {
    id: w
    property string conversationId: ""
    property string draft: ""            // what was written in the toast's field, to go on here
    signal ending()                      // closed by the user (not a reload): AskClaudeWindows forgets it

    // --- Tunables ---
    readonly property int startWidth: 640
    readonly property int startHeight: 760
    readonly property int nameLength: 48 // of the first request, in the title
    readonly property int edge: 8        // the panel from the window's sides
    readonly property int headH: 76      // the header's height: room above the name, as the field has below (Jari, #4502)
    readonly property int foot: 14       // below the panel, beyond its own pad: the field off the window's edge
    readonly property int headPad: 26    // the mark from the window's left edge, as the conversation's text

    implicitWidth: startWidth
    implicitHeight: startHeight
    color: look.bg     // the apps' glass (Tasks', the kit's AppLook), not a solid black
    // Claude's name for it, else its first request, as the history says: the title is how AskClaudeWindows.raise finds it
    readonly property string name: {
        if (conv.title !== "") return conv.title
        const first = conv.entries.find(e => e.kind === "you")
        const line = first ? first.text.split("\n")[0].trim() : ""
        return line.length > nameLength ? line.slice(0, nameLength).replace(/\s+\S*$/, "") + "…" : line
    }
    title: name !== "" ? "Ask Claude · " + name : "Ask Claude"
    onClosed: { ending(); destroy() }

    readonly property alias conversation: conv
    AskClaudeConversation {
        id: conv
        windowed: true
        card: AskClaudeSession.card
        viewing: panel.Window.active
    }
    Component.onCompleted: {
        conv.watch(conversationId)
        panel.field.begin(draft)
    }

    function send(text) { panel.send(text) }

    Kit.AppLook { id: look }
    Item {
        anchors.fill: parent
        // What the field leaves alone comes here. Of the shared keys only the sheet's fit a chat: the rest are the field's
        // (AskClaudeField), and Claude's card's ⏎ and Esc come through it
        Kit.AppKeys {
            app: "ask-claude"; c: look; sheet: sheet; list: panel.field.edit; marks: false
            sheetKeys: ["F1", "Ctrl /", "Ctrl ⇧/"]      // ? is typed into the field; / has Shift on some layouts
            // The window is the desktop's own shell's: the kit's ⌘Q would quit the bar and all with it
            does: ({ quit: () => {} })
        }
        Item {
            id: head
            width: parent.width
            height: w.headH
            AskClaudeGlyph {
                id: mark
                x: w.headPad
                anchors.verticalCenter: parent.verticalCenter
                size: 20
                running: conv.busy
            }
            Text {
                anchors { left: mark.right; leftMargin: 12; right: parent.right; rightMargin: w.headPad; verticalCenter: parent.verticalCenter }
                text: w.name !== "" ? w.name : "Ask Claude"
                elide: Text.ElideRight
                textFormat: Text.PlainText
                color: Theme.title
                font { family: Theme.font; pixelSize: Theme.size.text + 3; weight: Theme.weight.medium }
            }
        }
        AskClaudePanel {
            id: panel
            session: conv
            windowed: true
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: w.edge; rightMargin: w.edge; bottomMargin: w.foot }
            height: implicitHeight
            maxHeight: w.height - w.headH - w.foot
            background: w.color
            cardColor: "transparent"   // the window is the conversation's card; its field keeps its black box
            onClose: sheet.shown = false    // Esc in the field: the window stays, as its own ⌘W closes it
        }
    }
    Kit.KeySheet {
        id: sheet
        c: look
        groups: [
            { title: "Conversation", keys: [
                ["⏎", "Send"],
                ["⇧⏎", "A new line"],
                ["⌃C", "Stop Claude"],
                ["PgUp  PgDn", "Scroll the conversation"],
                Shared.like("copy", "⌘C", "Copy what is selected in the conversation"),
                Shared.like("paste", "⌘V", "Paste: a picture goes with the next request (files: drop them on the window)")] },
            { title: "Claude's card", keys: [
                ["⏎", "Allow"],
                ["Esc", "Deny"]] },
            { title: "Window", keys: [
                Shared.line("settings", "Ask Claude's settings, in the launcher"),
                ["⌃?  F1", "These keys (? alone is typed into the field)"],
                ["⌘W", "Close: the conversation stays in Ask Claude's history"]] }
        ]
    }
}
