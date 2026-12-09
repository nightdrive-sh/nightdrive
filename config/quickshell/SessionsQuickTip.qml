import QtQuick
import Quickshell

// A quick task's card above its icon in the bottom bar (SessionsQuick.qml), while the pointer is on the icon: what it
// came from, its whole text and a notification's message, large enough to read at a glance (#4594), and an arrow at the
// icon. Placed here, not by the compositor: a card that stops at the screen's edge must know how far it moved, for its
// arrow to stay at the icon.
PopupWindow {
    id: t
    required property var row              // quick.json's
    required property Item over            // its icon's cell in the bar
    required property real centre          // the cell's centre in the bar, which spans its screen
    required property size space           // that screen's

    // --- Tunables ---
    readonly property int maxW: 460
    readonly property int padX: 18
    readonly property int padY: 14
    readonly property int edge: 10         // from the screen's sides, as Ask Claude's card (ToastStack.floatEdge)
    readonly property int lift: 6          // the arrow's tip above the cell: 1 px above the bar, as Ask Claude's
    readonly property real bodyShare: 0.6  // of the screen's height a message may take; a longer one ends with …

    readonly property real textW: Math.min(maxW, space.width - 2 * edge) - 2 * padX
    readonly property string source: row.kind === "step" && row.task ? "#" + row.task.number + "  " + row.task.title
                                   : row.app ? row.app.name || "" : ""
    // Centred on the icon, kept off the screen's sides; but never so far in that the arrow would be on the rounded
    // corner (the bar's last icon with Ask Claude off), where the card goes nearer the side instead
    readonly property real corner: arrow.width / 2 + card.radius + 1
    readonly property real left: {
        const most = Math.max(space.width - edge - card.width, centre + corner - card.width)
        return Math.round(Math.max(edge, Math.min(centre - card.width / 2, most)))
    }

    anchor.item: over
    anchor.rect.x: left - (centre - over.width / 2)
    anchor.rect.y: -height - lift
    anchor.adjustment: PopupAdjustment.None
    implicitWidth: card.width
    implicitHeight: card.height + arrow.below
    color: "transparent"

    Rectangle {
        id: card
        width: col.width + 2 * t.padX
        height: Math.ceil(col.height) + 2 * t.padY
        radius: 8
        color: Theme.bg
        border { width: 1; color: Theme.border }
        Column {
            id: col
            x: t.padX; y: t.padY
            width: Math.ceil(Math.min(t.textW, Math.max(head.visible ? from.x + from.implicitWidth : 0, title.implicitWidth,
                                                        body.visible ? body.implicitWidth : 0, hint.implicitWidth)))
            spacing: 8
            Item {
                id: head
                visible: t.source !== ""
                width: parent.width; height: from.height
                SessionsQuickIcon { id: icon; row: t.row; size: 14; color: Theme.primary; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    id: from
                    x: icon.width + 8
                    width: parent.width - x
                    text: t.source
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: Theme.muted
                    font { family: Theme.font; pixelSize: Theme.size.body }
                }
            }
            Text {
                id: title
                width: parent.width
                text: t.row.title || ""   // a "later" row may have none (quick.py: SUMMARY), and null logs an error
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                lineHeight: 1.12
                color: Theme.title
                font { family: Theme.font; pixelSize: Theme.size.large; weight: Theme.weight.medium }
            }
            Text {
                id: body
                visible: text !== ""
                width: parent.width
                text: t.row.body || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                lineHeight: 1.12
                maximumLineCount: Math.max(1, Math.floor(t.bodyShare * t.space.height / (1.4 * Theme.size.text)))
                elide: Text.ElideRight
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.size.text }
            }
            Text {
                id: hint
                width: parent.width
                text: "Click opens  ·  right click clears"
                elide: Text.ElideRight
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.small }
            }
        }
    }
    CardArrow {
        id: arrow
        x: t.centre - t.left - width / 2
        y: card.height - border
        border: card.border.width
        borderColor: card.border.color
        color: card.color
    }
}
