import QtQuick
import Quickshell
import qs
import qs.kit

// What Claude proposes (#5133), over its field: a card for each, the newest last, and under them how much it read for your
// last message, as Mail counted it (lib/chat_read.py), not as Claude tells it. The cards say what is true of the mail: the
// senders, subjects and receivers are the index's. The keys stay in the field, and ⏎ there never accepts a card: ⇧Tab
// takes them to the newest one, ← → (h l) choose its button, ↑ ↓ (k j) another card, ⏎ presses, Esc goes back.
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
    signal leave()                          // the keys back to the field
    // The card the keys are on, by its id, as one may come or go meanwhile, and its button
    property string keyCard: ""
    property int keyAt: 0
    readonly property int keyIndex: activeFocus ? offers.findIndex(o => o.id === keyCard) : -1
    onOffersChanged: if (activeFocus && !offers.some(o => o.id === keyCard)) leave()
    function takeKeys() {
        if (!offers.length) return
        keyCard = offers[offers.length - 1].id
        keyAt = 0
        forceActiveFocus()
        show()
    }
    function card() { const l = keyIndex < 0 ? null : list.itemAt(keyIndex); return l ? l.item : null }
    function show() {
        const l = keyIndex < 0 ? null : list.itemAt(keyIndex)
        // One taller than the room for it: its buttons, which ⏎ presses
        if (l) view.contentY = Math.max(0, Math.min(l.height > view.height ? l.y + l.height - view.height : l.y, view.contentHeight - view.height))
    }
    // ⏎ presses only what can be seen: the card's buttons, at its foot
    function inSight() {
        const l = keyIndex < 0 ? null : list.itemAt(keyIndex), foot = l ? l.y + l.height - view.contentY : 0
        return !!l && foot > 40 && foot <= view.height + 2
    }
    function press() { if (inSight()) card().press(); else show() }
    Keys.onPressed: e => {
        const k = e.key, it = card()
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) return
        e.accepted = true
        if (k === Qt.Key_Escape || k === Qt.Key_Tab || !it) leave()
        else if (k === Qt.Key_Left || k === Qt.Key_H) keyAt = 0
        else if (k === Qt.Key_Right || k === Qt.Key_L) keyAt = 1
        else if (k === Qt.Key_Up || k === Qt.Key_K || k === Qt.Key_Down || k === Qt.Key_J) {
            const to = keyIndex + (k === Qt.Key_Up || k === Qt.Key_K ? -1 : 1)
            if (to >= offers.length) leave()
            else if (to >= 0) { keyCard = offers[to].id; keyAt = 0; show() }
        }
        // What the card holds that doesn't fit it
        else if (k === Qt.Key_PageUp || k === Qt.Key_PageDown || k === Qt.Key_Space)
        {
            const d = k === Qt.Key_PageUp || k === Qt.Key_Space && e.modifiers & Qt.ShiftModifier ? -1 : 1, l = list.itemAt(keyIndex)
            it.scroll(d)
            if (l.height > view.height) view.contentY = Math.max(l.y, Math.min(l.y + l.height - view.height, view.contentY + d * 80))
        }
        else if ((k === Qt.Key_Return || k === Qt.Key_Enter) && !e.isAutoRepeat) press()
    }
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
        // The newest in sight, but not from under the keys: a card that comes meanwhile leaves theirs where it is
        onContentHeightChanged: if (root.keyIndex >= 0) root.show(); else contentY = Math.max(0, contentHeight - height)
        Column {
            id: cards
            width: view.width
            spacing: 8
            Repeater {
                id: list
                // By id: the same card stays, with its ticks, as the list is read again
                model: ScriptModel { values: root.offers; objectProp: "id" }
                delegate: Loader {
                    id: slot
                    required property var modelData
                    required property int index
                    readonly property int keyAt: index === root.keyIndex ? root.keyAt : -1
                    width: cards.width
                    sourceComponent: modelData.action === "reply" ? reply : threads
                    Component {
                        id: threads
                        OfferThreads {
                            c: root.c; win: root.win; offer: slot.modelData; keyAt: slot.keyAt
                            busy: root.acts.busy === offer.id
                            onAccept: ts => root.acts.accept(offer, ts, root.done)
                            onDismiss: root.acts.dismiss(offer, root.done)
                            onOpenThread: id => root.openThread(id)
                        }
                    }
                    Component {
                        id: reply
                        OfferReply {
                            c: root.c; offer: slot.modelData; keyAt: slot.keyAt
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
