import QtQuick
import Quickshell
import qs

// What Claude proposes, over ClaudeChat's field (its `over`): a card for each proposal that waits, the newest last
// (Mail's #5133, Calendar's #5132, Files' #5154, Forge's #5403). The app gives the card (`cardType`, or `cardOf(offer)`
// where they differ: a Component whose item has offer, busy, keyRow, keyAt, rows (those the keys go through), signals
// accept(items) and drop(which), press() for ⏎, and where they do something dropKey() and scroll(d)) and what its
// buttons do (`acts`: accept(offer, items), drop(offer, which), busy: the proposal under way).
// The keys stay in the field, and ⏎ there never accepts: ⇧Tab takes them to the newest card's buttons. ↑ ↓ (k j) go
// through its changes and the cards, ⏎ accepts the one the keys are on, d (Del) drops it, ← → (h l) choose between the
// buttons under a card, PgUp PgDn (Space) scroll what doesn't fit it, Esc goes back.
Column {
    id: root
    required property QtObject c
    required property var acts
    property Component cardType: null
    property var cardOf: offer => cardType
    property var offers: []
    property real most: 300                 // the cards' height at most, then they scroll
    signal leave()
    // Where the keys are: a card by its id (one may come or go meanwhile), its row (-1: its buttons), the button
    property string keyCard: ""
    property int keyRow: -1
    property int keyAt: 0
    readonly property int keyIndex: activeFocus ? offers.findIndex(o => o.id === keyCard) : -1
    onOffersChanged: {
        if (!activeFocus) return
        // Not keyIndex, which may still be of the offers before
        if (!offers.some(o => o.id === keyCard)) leave()
        else Qt.callLater(keepRow)
    }
    // Rows gone from the keys' card: they stay on its last one. Once the cards have the new offers: counted at once, it
    // was from the card that stood at that place before, and the keys went to another change (found in review)
    function keepRow() { if (keyIndex >= 0) keyRow = Math.min(keyRow, open(keyIndex) - 1) }
    // The rows the keys go through: how many the card has
    function open(i) { const l = list.itemAt(i); return l && l.item ? l.item.rows.length : 0 }
    function takeKeys() {
        if (!offers.length) return
        keyCard = offers[offers.length - 1].id
        keyRow = -1
        keyAt = 0
        forceActiveFocus()
        show()
    }
    // A proposal clicked in the calendar: its card in sight
    function showOffer(id) {
        const i = offers.findIndex(o => o.id === id), l = i < 0 ? null : list.itemAt(i)
        if (l) view.contentY = Math.max(0, Math.min(l.y, view.contentHeight - view.height))
    }
    function card() { const l = keyIndex < 0 ? null : list.itemAt(keyIndex); return l ? l.item : null }
    function show() {
        const l = keyIndex < 0 ? null : list.itemAt(keyIndex)
        if (l) view.contentY = Math.max(0, Math.min(l.height > view.height ? l.y + l.height - view.height : l.y, view.contentHeight - view.height))
    }
    // ⏎ presses only the buttons that can be seen, at the card's foot
    function inSight() {
        const l = keyIndex < 0 ? null : list.itemAt(keyIndex), foot = l ? l.y + l.height - view.contentY : 0
        return !!l && foot > 40 && foot <= view.height + 2
    }
    function press() { if (keyRow >= 0 || inSight()) card().press(); else show() }
    // What a card holds that doesn't fit it, and a card that doesn't fit the room
    function scroll(d) {
        const l = list.itemAt(keyIndex)
        if (l.item.scroll) l.item.scroll(d)
        if (l.height > view.height) view.contentY = Math.max(l.y, Math.min(l.y + l.height - view.height, view.contentY + d * 80))
    }
    function step(d) {
        let i = keyIndex
        // A card's rows 0…n-1, then its buttons (-1 in keyRow, n here)
        const n = open(i)
        const at = (keyRow === -1 ? n : keyRow) + d
        if (at < 0) { if (i === 0) return; i--; keyCard = offers[i].id; keyRow = -1 }
        else if (at > n) { if (i === offers.length - 1) { leave(); return } keyCard = offers[i + 1].id; keyRow = open(i + 1) ? 0 : -1 }
        else keyRow = at === n ? -1 : at
        keyAt = 0
        show()
    }
    Keys.onPressed: e => {
        const k = e.key, it = card()
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) return
        e.accepted = true
        if (k === Qt.Key_Escape || k === Qt.Key_Tab || !it) leave()
        else if (k === Qt.Key_Up || k === Qt.Key_K) step(-1)
        else if (k === Qt.Key_Down || k === Qt.Key_J) step(1)
        else if ((k === Qt.Key_Left || k === Qt.Key_H) && keyRow === -1) keyAt = 0
        else if ((k === Qt.Key_Right || k === Qt.Key_L) && keyRow === -1) keyAt = 1
        else if (k === Qt.Key_D || k === Qt.Key_Delete) { if (it.dropKey) it.dropKey() }
        else if (k === Qt.Key_PageUp || k === Qt.Key_PageDown || k === Qt.Key_Space) scroll(k === Qt.Key_PageUp || k === Qt.Key_Space && e.modifiers & Qt.ShiftModifier ? -1 : 1)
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
                    width: cards.width
                    sourceComponent: root.cardOf(modelData)
                    onLoaded: {
                        item.offer = Qt.binding(() => slot.modelData)
                        item.busy = Qt.binding(() => root.acts.busy === slot.modelData.id)
                        item.keyRow = Qt.binding(() => slot.index === root.keyIndex ? root.keyRow : -2)
                        item.keyAt = Qt.binding(() => root.keyAt)
                        item.accept.connect(items => root.acts.accept(slot.modelData, items))
                        item.drop.connect(which => root.acts.drop(slot.modelData, which))
                    }
                }
            }
        }
    }
}
