import QtQuick
import Quickshell
import qs
import qs.kit

// What Claude proposes (#5133), over its field: a card for each, the newest last, and under them how much it read for your
// last message, as Mail counted it (lib/chat_read.py), not as Claude tells it. The cards say what is true of the mail: the
// senders, subjects and receivers are the index's. The keys stay in the field, and ⏎ there never accepts a card.
Column {
    id: root
    required property QtObject c
    required property var win
    required property var acts              // OfferActs.qml
    property var offers: []
    property var read: ({ threads: [], left: 0 })
    property bool running: false            // it is still reading
    property real most: 300                 // the cards' height at most, then they scroll
    signal done()
    signal openThread(string id)
    spacing: 8
    bottomPadding: 10

    Flickable {
        id: view
        width: parent.width
        height: Math.min(root.most, cards.implicitHeight)
        visible: root.offers.length > 0
        clip: true
        contentHeight: cards.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        acceptedButtons: Qt.NoButton
        TouchScroll { view: view }
        // The newest in sight
        onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
        Column {
            id: cards
            width: view.width
            spacing: 8
            Repeater {
                // By id: the same card stays, with its ticks, as the list is read again
                model: ScriptModel { values: root.offers; objectProp: "id" }
                delegate: Loader {
                    id: slot
                    required property var modelData
                    width: cards.width
                    sourceComponent: modelData.action === "reply" ? reply : threads
                    Component {
                        id: threads
                        OfferThreads {
                            c: root.c; win: root.win; offer: slot.modelData
                            busy: root.acts.busy === offer.id
                            onAccept: ts => root.acts.accept(offer, ts, root.done)
                            onDismiss: root.acts.dismiss(offer, root.done)
                            onOpenThread: id => root.openThread(id)
                        }
                    }
                    Component {
                        id: reply
                        OfferReply {
                            c: root.c; offer: slot.modelData
                            onAccept: root.acts.write(offer, root.done)
                            onDismiss: root.acts.dismiss(offer, root.done)
                            onOpenThread: id => root.openThread(id)
                        }
                    }
                }
            }
        }
    }
    Text {
        visible: root.read.threads.length > 0
        textFormat: Text.PlainText
        x: 8
        width: parent.width - 16
        wrapMode: Text.Wrap
        text: (root.running ? "Reading: " : "Read for this answer: ") + root.read.threads.length
              + (root.read.threads.length === 1 ? " thread" : " threads") + (root.read.left ? ", " + root.read.left + " left unread (its limit)" : "")
        color: root.read.left ? root.c.warning : root.c.faint
        font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
}
