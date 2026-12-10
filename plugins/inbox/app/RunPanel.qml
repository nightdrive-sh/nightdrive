import QtQuick
import qs
import qs.kit

// The card before a run button runs (#3132's decision): the whole command, the folder it runs in and who asked for it,
// and only Enter (or Run) runs it, as an argv without a shell (config/inbox/press.py with --yes). Esc or a click outside
// cancels. Everything on it is plain text: the command is the sender's, and nothing in it may style or hide itself.
// Kit parts in today's style, as Files' Print panel (#4927, #4973): the command in the kit's code block look (Claude's
// replies'), the answers large AppButtons with their keys as caps.
AppPanel {
    id: root
    // What it shows is what runs, whatever message is open by the time of the answer (the list may change under it)
    property string messageId: ""
    property int index: -1               // the button's place among the message's
    property var action: null            // the run button: { label, argv, dir, line }
    property string sender: ""           // the message's sender line
    property bool unknown: false         // not from a Claude session or an app
    signal answered(bool ok)
    cardWidth: 560
    onOutsideTapped: answered(false)
    onVisibleChanged: if (visible) forceActiveFocus()
    Keys.onReturnPressed: answered(true)
    Keys.onEnterPressed: answered(true)
    Keys.onEscapePressed: answered(false)
    function ask(messageId, index, action, sender, unknown) {
        root.messageId = messageId; root.index = index
        root.action = action; root.sender = sender; root.unknown = unknown
        visible = true
    }

    Text {
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: "Run “" + (root.action ? root.action.label : "") + "”?"
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
    }
    Label { text: "Command" }
    Rectangle {
        width: parent.width
        height: command.implicitHeight + 24
        radius: 8
        color: root.c.codeBlock
        Text {
            id: command
            x: 12; y: 12
            width: parent.width - 24
            lineHeight: 1.3
            wrapMode: Text.WrapAnywhere
            textFormat: Text.PlainText
            text: root.action ? root.action.line : ""
            font.family: root.c.mono; font.pixelSize: Theme.size.small
            color: root.c.accent
        }
    }
    Label { text: "In" }
    Text {
        width: parent.width
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
        text: root.action ? root.action.dir : ""
        font.family: root.c.mono; font.pixelSize: Theme.size.small
        color: root.c.text
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.unknown ? "Left by " + root.sender + ", not by a Claude session or an app."
                           : "Left by " + root.sender + ". It runs in the background; its output goes to a log."
        font.family: root.c.font; font.pixelSize: Theme.size.small
        color: root.unknown ? root.c.danger : root.c.dim
    }
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "play"; label: "Run"; cap: "⏎"
            onClicked: root.answered(true)
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.answered(false)
        }
    }

    component Label: Text {
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
        color: root.c.faint
    }
}
