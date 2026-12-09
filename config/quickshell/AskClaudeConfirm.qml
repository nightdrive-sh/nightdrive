import QtQuick
import qs.kit as Kit

// Claude's confirmation card inside Ask Claude's conversation (AskClaudeThread.qml), for a short request while the
// conversation is in view: ClaudeConfirm.qml decides that, and keeps its rules (the countdown, Enter only once typing
// has stopped); this only shows it, compactly. Enter allows and Esc denies, in Ask Claude's field (AskClaudeField.qml),
// and its own buttons for the mouse.
// A long request (a mail's text) gets the full card instead, which wants it read to the end.
Rectangle {
    id: root
    property var card: null              // ClaudeConfirm: req, left, keyArmed
    property int fontSize: 17
    readonly property var req: card ? card.req : ({})

    // Its buttons are the kit's AppButton with their keys as caps, as the desktop's card (ClaudeConfirm.qml) and Tasks'
    // own Allow / Deny have them (#4917)
    Kit.AppLook { id: look }

    height: body.implicitHeight + 24
    radius: 10
    color: Theme.card
    border { color: Theme.warning; width: 1 }

    Column {
        id: body
        x: 14; y: 12
        width: parent.width - 28
        spacing: 10

        Row {
            width: parent.width
            spacing: 10
            Text {
                id: glyph
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(root.req.glyph || "shield-alert")
                color: Theme.warning
                font { family: Icons.family; pixelSize: 18 }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - glyph.width - 10
                // An act's title says what it does ("Send an email"); an Ask names the kind, then the tool
                text: root.req.heading || "Claude asks to: " + (root.req.title || "")
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: Theme.title
                font { family: Theme.font; pixelSize: root.fontSize - 3; weight: Theme.weight.demibold }
            }
        }
        Repeater {
            model: root.req.fields || []
            ClaudeConfirmField {
                required property var modelData
                width: body.width
                entry: modelData
            }
        }
        Text {      // what follows from allowing it: a read goes to Anthropic, a change can be undone, a delete maybe not
            visible: !!root.req.note
            width: parent.width
            text: root.req.note || ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.dim
            font { family: Theme.font; pixelSize: Theme.size.small }
        }
        Text {
            text: "Denied in " + (root.card ? root.card.left : 0) + " s"
            color: root.card && root.card.left <= 10 ? Theme.warning : Theme.dim
            font { family: Theme.font; pixelSize: Theme.size.small }
        }
        // Its buttons under it, on the left where the eye already is; a click counts after the same moment as Enter
        Row {
            spacing: 8
            Kit.AppButton {
                c: look; strong: true
                glyph: "check"; label: "Allow"; cap: "⏎"
                opacity: root.card && root.card.armed ? 1 : 0.4
                onClicked: if (root.card && root.card.armed) root.card.decide("allow")
            }
            Kit.AppButton {
                c: look
                glyph: "x"; label: "Deny"; cap: "Esc"
                onClicked: if (root.card) root.card.decide("deny")
            }
        }
    }
}
