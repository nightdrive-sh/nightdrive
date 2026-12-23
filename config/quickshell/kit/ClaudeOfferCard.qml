import QtQuick
import qs

// A proposal of Claude's made of changes, in ClaudeOfferCards (Calendar's OfferCard, #5132; Files' FileOfferCard, #5154):
// a heading and what a yes means, a row for each change with its ✓ (make that one) and ✕ (drop it), and the buttons that
// make or drop all that wait. The app says how a change looks (look), what goes with it (group) and what a click on it
// shows (opened). What it puts inside stands over the buttons.
Rectangle {
    id: root
    required property QtObject c
    property var offer: ({ items: [] })     // { id, items: [{ n, state, … the app's own }] }
    property bool busy: false
    property int keyRow: -2                 // the keys' row (its index), the buttons' line (-1), or elsewhere (-2)
    property int keyAt: 0                   // the button on that line
    signal accept(var items)
    signal drop(var which)                  // a change's n, or "all"
    signal opened(var item)

    // The rows shown, which the keys go through: those that wait first
    property var rows: open
    readonly property var open: offer.items.filter(i => i.state === "open")
    readonly property var openRows: rows.filter(i => i.state === "open")
    property string heading: openRows.length === 1 ? "Claude proposes a change" : "Claude proposes " + openRows.length + " changes"
    property string note: ""
    // item => { glyph, danger: a warning's colour on it, title, lines: [{ text, color, path: broken anywhere, its middle
    // out when long; most: rows at most }] }
    property var look: item => ({ glyph: "", title: "", lines: [] })
    property var group: item => [item]      // what a row's ✓ makes
    property int titleElide: Text.ElideRight
    default property alias inside: extra.data

    function waits(at) { return at >= 0 && at < rows.length && rows[at].state === "open" }
    function press() { if (keyRow < 0) buttons.press(); else if (waits(keyRow)) accept(group(rows[keyRow])) }
    function dropKey() { if (waits(keyRow)) drop(rows[keyRow].n) }

    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: c.divider
    component Line: Text {
        textFormat: Text.PlainText
        width: parent.width
        wrapMode: Text.Wrap
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 6
        Line { text: root.heading; color: root.c.title; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold }
        Line { text: root.note }
        Repeater {
            model: root.rows
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool waits: modelData.state === "open"
                readonly property var its: root.look(modelData)
                width: col.width
                height: words.implicitHeight + 12
                radius: 8
                color: index === root.keyRow ? root.c.sel : over.hovered ? root.c.hover : "transparent"
                HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.opened(row.modelData) }
                Text {
                    x: 6; y: 7
                    textFormat: Text.PlainText
                    text: Icons.g(row.its.glyph)
                    font.family: Icons.family; font.pixelSize: 15
                    color: row.its.danger ? root.c.danger : root.c.dim
                    opacity: row.waits ? 1 : 0.5
                }
                Column {
                    id: words
                    x: 30; y: 6
                    width: parent.width - x - tools.width - 6
                    spacing: 1
                    Line {
                        wrapMode: Text.NoWrap
                        elide: root.titleElide
                        text: row.its.title
                        color: row.waits ? root.c.title : root.c.dim; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
                    }
                    Repeater {
                        model: row.its.lines
                        delegate: Line {
                            required property var modelData
                            width: words.width
                            wrapMode: modelData.path ? Text.WrapAtWordBoundaryOrAnywhere : Text.Wrap
                            maximumLineCount: modelData.path ? 3 : modelData.most || 1000
                            elide: modelData.path ? Text.ElideMiddle : modelData.most ? Text.ElideRight : Text.ElideNone
                            text: modelData.text
                            color: modelData.color || root.c.dim
                        }
                    }
                }
                Row {
                    id: tools
                    visible: row.waits
                    anchors.right: parent.right; anchors.rightMargin: 2; y: 2
                    spacing: 0
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "check"; tip: "Accept this one"; keys: "⏎"; tipAlign: "right"
                        onClicked: root.accept(root.group(row.modelData))
                    }
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "x"; tip: "Drop it"; keys: "d"; tipAlign: "right"
                        onClicked: root.drop(row.modelData.n)
                    }
                }
            }
        }
        Item { width: 1; height: 4 }
        Column { id: extra; width: parent.width }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            visible: root.openRows.length > 0
            glyph: "check"
            label: root.openRows.length === 1 ? "Accept" : "Accept all " + root.openRows.length
            dismissLabel: root.openRows.length === 1 ? "Drop" : "Drop all"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.open)
            onDismiss: root.drop("all")
        }
    }
}
