import QtQuick
import qs
import qs.kit
import "sender.js" as Sender

// A proposal of Claude's to archive, move or mark threads (#5133): every one of them with its sender, subject and date, from
// Mail's own index. A click on a box leaves one out, on the row opens it. The button does it to those ticked, as Mail's own
// keys do, and ⌘Z takes it back (OfferActs.qml).
Rectangle {
    id: root
    required property QtObject c
    required property var win
    property var offer: ({ action: "move", to: "", threads: [] })    // lib/chat_offer.py's: { id, action, to, threads: [{ thread, subject, from, date, messages }] }
    property bool busy: false
    property int keyRow: -2                 // -1: the keys on its buttons (the kit's ClaudeOfferCards), -2 elsewhere
    property int keyAt: 0
    readonly property var rows: []
    function press() { buttons.press() }
    function scroll(d) { list.contentY = Math.max(0, Math.min(list.contentHeight - list.height, list.contentY + d * 80)) }
    property var off: ({})                  // the threads left out
    readonly property var chosen: offer.threads.filter(t => !off[t.thread])
    signal accept(var threads)
    signal drop(var which)
    signal openThread(string id)
    function words(n) {
        const many = n + (n === 1 ? " thread" : " threads")
        return { archive: "Archive " + many, move: "Move " + many + " to " + (offer.to === "INBOX" ? "Inbox" : offer.to),
                 read: "Mark " + many + " read", unread: "Mark " + many + " unread" }[offer.action]
    }
    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: c.divider
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 10
        Text {
            textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: root.words(root.offer.threads.length) + "?"
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        }
        ListView {
            id: list
            width: parent.width
            height: Math.min(contentHeight, 5.5 * 40)
            clip: true
            model: root.offer.threads
            boundsBehavior: Flickable.StopAtBounds
            acceptedButtons: Qt.NoButton
            TouchScroll { view: list }
            delegate: Item {
                id: row
                required property var modelData
                readonly property bool on: !root.off[modelData.thread]
                width: list.width
                height: 40
                opacity: on ? 1 : 0.5
                Rectangle { anchors.fill: parent; anchors.leftMargin: 26; radius: 6; color: over.hovered ? root.c.hover : "transparent" }
                Item {
                    width: 26; height: parent.height
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 16; height: 16; radius: 4
                        color: row.on ? root.c.sel : "transparent"
                        border.color: root.c.line
                        Text {
                            textFormat: Text.PlainText
                            anchors.centerIn: parent
                            visible: row.on
                            text: Icons.g("check"); font.family: Icons.family; font.pixelSize: 11
                            color: root.c.title
                        }
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { const o = Object.assign({}, root.off); o[row.modelData.thread] = row.on; root.off = o } }
                }
                Item {
                    anchors.fill: parent; anchors.leftMargin: 32; anchors.rightMargin: 6
                    HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: root.openThread(row.modelData.thread) }
                    Text {
                        id: who
                        textFormat: Text.PlainText
                        y: 3
                        width: parent.width - when.width - 8
                        elide: Text.ElideRight
                        // One sender with its address, as a name can say anything
                        text: row.modelData.from.length === 1 ? Sender.name(row.modelData.from[0]) + "  " + Sender.address(row.modelData.from[0])
                                                              : row.modelData.from.map(f => Sender.name(f)).join(", ")
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    Text {
                        id: when
                        textFormat: Text.PlainText
                        anchors.right: parent.right; y: 3
                        text: root.win.when(row.modelData.date)
                        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    Text {
                        textFormat: Text.PlainText
                        y: 19
                        width: parent.width
                        elide: Text.ElideRight
                        text: row.modelData.subject.replace(/\s+/g, " ") || "(no subject)"
                        color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.small
                    }
                }
            }
        }
        Text {
            visible: list.contentHeight > list.height
            textFormat: Text.PlainText
            text: "Scroll for all " + root.offer.threads.length
            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: ({ archive: "archive", move: "folder-input", read: "mail-open", unread: "mail" })[root.offer.action]
            label: root.words(root.chosen.length)
            able: root.chosen.length > 0
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.chosen)
            onDismiss: root.drop("all")
        }
    }
}
