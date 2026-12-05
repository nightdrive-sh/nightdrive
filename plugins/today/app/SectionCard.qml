import QtQuick
import qs
import qs.kit

// One part of the whole day as a card in ReviewList's grid (Jari 5.12.): its heading, its first few rows (Store's
// overviewMax) and Show all, or the line saying there is nothing; a click on the heading or Show all shows the part
// whole. Its rows are Store's rows card.first … card.last, so j k and the pick are the list's.
Rectangle {
    id: root
    required property QtObject c
    required property QtObject store
    property var card: ({ first: 0, last: -1, key: "" })
    property bool active: false
    signal picked()                          // a row was clicked: the keys come back to the review
    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.45)
    radius: 12
    implicitHeight: col.implicitHeight + 18

    // The row item of Store's row i, if it is in this card (ReviewList brings it into sight, w's menu opens at it)
    function itemAt(i) {
        for (const ch of col.children) if (ch.rowIndex === i) return ch
        return null
    }

    Column {
        id: col
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 8
        anchors.topMargin: 6
        spacing: 1
        Repeater {
            model: root.card.last - root.card.first + 1
            delegate: ItemRow {
                required property int index
                width: col.width
                c: root.c
                r: root.store.rowData[root.card.first + index]
                rowIndex: root.card.first + index
                selected: rowIndex === root.store.index
                active: root.active
                onPicked: { root.store.pick(rowIndex); root.picked() }
                onOpened: root.store.open(rowIndex)
                onHeadClicked: root.store.view = root.card.key
            }
        }
    }
}
