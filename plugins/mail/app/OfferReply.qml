import QtQuick
import qs
import qs.kit

// A reply Claude proposes (#5133): who it goes to, with their addresses, and its whole text, before it is anywhere else. Open
// puts it in the writing window, where you change it and send it. A receiver Claude added, or no message of the thread is from
// or to, is in the warning colour, here and there: it may be a mail's doing. So is the count of other threads Claude had read: what they said can
// be in the text.
Rectangle {
    id: root
    required property QtObject c
    property var offer: ({ subject: "", to: [], cc: [], text: "", outside: [], drafts: 0, others: 0 })    // lib/chat_offer.py's: { id, thread, subject, to, cc, text, outside, drafts, others }
    property bool busy: false
    property int keyRow: -2                 // -1: the keys on its buttons (the kit's ClaudeOfferCards), -2 elsewhere
    property int keyAt: 0
    readonly property var rows: []
    function press() { buttons.press() }
    function scroll(d) { view.contentY = Math.max(0, Math.min(view.contentHeight - view.height, view.contentY + d * 60)) }
    signal accept(var items)
    signal drop(var which)
    signal openThread(string id)
    readonly property var receivers: offer.to.map(p => Object.assign({ row: "To" }, p)).concat(offer.cc.map(p => Object.assign({ row: "Cc" }, p)))
    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: offer.outside.length ? c.warning : c.divider
    component Line: Text {
        textFormat: Text.PlainText
        width: col.width
        wrapMode: Text.Wrap
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 8
        Line {
            text: root.offer.subject.replace(/\s+/g, " ")
            elide: Text.ElideRight; maximumLineCount: 2
            color: subject.hovered ? root.c.accent : root.c.title; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            HoverHandler { id: subject; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: root.openThread(root.offer.thread) }
        }
        Column {
            width: parent.width
            spacing: 2
            Repeater {
                model: root.receivers
                Line {
                    required property var modelData
                    text: modelData.row + "  " + (modelData.name ? modelData.name.replace(/\s+/g, " ") + "  " : "") + modelData.address
                          + (modelData.added ? "  · added by Claude" : modelData.outside ? "  · not in this thread" : "")
                    wrapMode: Text.WrapAnywhere
                    color: modelData.outside ? root.c.warning : root.c.dim
                }
            }
        }
        Flickable {
            id: view
            width: parent.width
            height: Math.min(contentHeight, 200)
            contentHeight: body.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            acceptedButtons: Qt.NoButton
            TouchScroll { view: view }
            Line { id: body; text: root.offer.text; lineHeight: 1.25; color: root.c.text }
        }
        Line {
            visible: view.contentHeight > view.height
            text: "Scroll for the rest"
            color: root.c.faint; font.pixelSize: Theme.size.caption
        }
        Line {
            visible: !!root.offer.quotes
            text: "The message it answers goes along, quoted under the text"
            color: root.offer.outside.length ? root.c.warning : root.c.dim; font.pixelSize: Theme.size.caption
        }
        Line {
            visible: root.offer.others > 0
            text: "Claude had read " + root.offer.others + (root.offer.others === 1 ? " other thread" : " other threads")
                  + " too: check that nothing of them is in the text"
            font.pixelSize: Theme.size.caption
        }
        Line {
            visible: root.offer.drafts > 0
            text: "You have a draft that answers the same message: send only one"
            color: root.c.warning; font.pixelSize: Theme.size.caption
        }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: "mail-pen"
            label: "Open to check and send"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept([])
            onDismiss: root.drop("all")
        }
    }
}
