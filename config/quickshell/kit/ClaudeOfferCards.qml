import QtQuick
import Quickshell
import qs

// What Claude proposes, over ClaudeChat's field (its `over`): a card for each proposal that waits, the newest last
// (Calendar's #5132, Files' #5154). The app gives the card (`cardType`: a Component whose item has offer, busy, keyRow,
// keyAt, signals accept(items) and drop(which), press() and dropKey() for the keys, and optionally rows, those they go
// through) and what its buttons do (`acts`: accept(offer, items), drop(offer, which), busy: the proposal under way).
// The keys stay in the field, and ⏎ there never accepts: ⇧Tab takes them to the newest card's buttons, as Mail's
// (#5133). ↑ ↓ (k j) go through its changes and the cards, ⏎ accepts the one the keys are on, d (Del) drops it, ← → (h l)
// choose between the buttons under a card, Esc goes back.
Column {
    id: root
    required property QtObject c
    required property var acts
    required property Component cardType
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
        if (keyIndex < 0) { leave(); return }
        keyRow = Math.min(keyRow, open(keyIndex) - 1)
    }
    // The rows the keys go through: a card may show its own (Files' folds an original's trash into its conversion)
    function open(i) {
        const l = list.itemAt(i)
        return l && l.item && l.item.rows !== undefined ? l.item.rows.length : offers[i].items.filter(x => x.state === "open").length
    }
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
    function step(d) {
        let i = keyIndex
        // A card's rows 0…n-1, then its buttons (-1 in keyRow, n here)
        const n = open(i)
        const at = (keyRow === -1 ? n : keyRow) + d
        if (at < 0) { if (i === 0) return; i--; keyCard = offers[i].id; keyRow = -1 }
        else if (at > n) { if (i === offers.length - 1) { leave(); return } keyCard = offers[i + 1].id; keyRow = 0 }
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
        else if (k === Qt.Key_D || k === Qt.Key_Delete) it.dropKey()
        else if ((k === Qt.Key_Return || k === Qt.Key_Enter) && !e.isAutoRepeat) it.press()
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
        onContentHeightChanged: if (root.keyIndex >= 0) root.show(); else contentY = Math.max(0, contentHeight - height)
        Column {
            id: cards
            width: view.width
            spacing: 8
            Repeater {
                id: list
                model: ScriptModel { values: root.offers; objectProp: "id" }
                delegate: Loader {
                    id: slot
                    required property var modelData
                    required property int index
                    width: cards.width
                    sourceComponent: root.cardType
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
