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
    cardWidth: Math.min(620, width - 80)
    padX: width < 480 ? 20 : 32
    padY: 32
    footerGap: 10
    spacing: 14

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

    Text { width: parent.width; text: "Feeds"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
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
    Text {
        width: parent.width; wrapMode: Text.Wrap; color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small
        text: "Fetched when Reader opens and every half hour while it is open. In a terminal: reader import FILE.opml, reader export."
    }
    // The answers as the kit's panels have them (AppPrompt, AppConfirm): large pills with their keys as caps
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "plus"; label: "Add a feed"; cap: "A"; onClicked: { root.close(); root.app.addFeed() } }
        AppButton { c: root.c; large: true; panelAnswer: true; glyph: "refresh-cw"; label: root.app.store.fetching ? "Fetching…" : "Fetch now"; cap: "R"; busy: root.app.store.fetching; onClicked: root.app.store.fetch() }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Close"; cap: "Esc"; onClicked: root.close() }
    }
}
