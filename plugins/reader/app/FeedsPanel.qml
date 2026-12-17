import QtQuick
import qs
import qs.kit

// The feeds (⌘, or launcher › Settings › Apps › Reader): each with its address and what went wrong at its last fetch,
// a button to remove it, and Add a feed. ↑ ↓ pick one, Delete removes it (after asking).
AppPanel {
    id: root
    required property var app           // the window: store, askRemove(), sources
    signal closed()
    visible: false
    cardWidth: 620

    property int current: 0
    readonly property var feeds: app.store.feeds
    function open() { current = 0; visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }
    function remove(i) {
        const f = feeds[i]
        if (!f) return
        close()
        app.askRemove(app.sources.findIndex(s => s.key === f.id))
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key
        if (k === Qt.Key_Escape || (k === Qt.Key_Comma && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)))) close()
        else if (k === Qt.Key_Down || k === Qt.Key_J) current = Math.min(feeds.length - 1, current + 1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) current = Math.max(0, current - 1)
        else if (k === Qt.Key_Delete || k === Qt.Key_Backspace) remove(current)
        else if (k === Qt.Key_A || k === Qt.Key_N) { close(); app.addFeed() }
        else if (k === Qt.Key_R) app.store.fetch()
        e.accepted = true
    }

    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; width: parent.width - escHint.width; text: "Feeds"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "esc"; tint: root.c.faint }
    }
    Text {
        visible: root.feeds.length === 0
        text: "No feeds yet."
        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small
    }
    // The list scrolls past ten feeds
    Flickable {
        width: parent.width
        height: Math.min(contentHeight, 52 * 9)
        contentHeight: list.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: list
            width: parent.width
            spacing: 2
            Repeater {
                model: root.feeds
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    width: list.width; height: 50; radius: 8
                    color: index === root.current ? c.sel : rowHover.hovered ? c.hover : "transparent"
                    HoverHandler { id: rowHover }
                    TapHandler { onTapped: root.current = row.index }
                    Column {
                        anchors.left: parent.left; anchors.leftMargin: 14
                        anchors.right: trash.left; anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 4
                        Text {
                            width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                            text: row.modelData.title + (row.modelData.unread ? "   " + row.modelData.unread + " unread" : "")
                            color: c.title; font.family: c.font; font.pixelSize: Theme.size.small
                        }
                        Text {
                            width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText
                            text: row.modelData.error ? "Didn't load: " + row.modelData.error : row.modelData.url
                            color: row.modelData.error ? c.danger : c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
                        }
                    }
                    AppIconButton {
                        id: trash
                        anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        c: root.c; glyph: "trash-2"; tip: "Remove"; keys: "Delete"; tipAlign: "right"
                        onClicked: root.remove(row.index)
                    }
                }
            }
        }
    }
    Row {
        spacing: 24
        AppKeyAction { c: root.c; keys: "A"; label: "Add a feed"; color: c.primary; hoverColor: c.title; onClicked: { root.close(); root.app.addFeed() } }
        AppKeyAction { c: root.c; keys: "R"; label: root.app.store.fetching ? "Fetching…" : "Fetch now"; onClicked: root.app.store.fetch() }
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "Fetched when Reader opens and every half hour while it is open. In a terminal: reader import FILE.opml, reader export."
    }
}
