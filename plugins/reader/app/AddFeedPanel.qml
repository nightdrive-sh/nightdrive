import QtQuick
import qs
import qs.kit

// Adding a feed (⌘N, ⌘V, the + button): paste a feed's address or just the site's, and Reader finds its feed
// (lib/reader.py add). What the clipboard holds is pasted in at once when it looks like an address.
AppPanel {
    id: root
    required property var app           // the window: store
    signal closed()
    visible: false
    cardWidth: 560

    property string error: ""
    function open(paste) {
        error = ""
        field.text = ""
        visible = true
        field.forceActiveFocus()
        if (paste) {
            field.paste()
            if (!/^\s*(https?:\/\/|feed:\/\/)?[\w.-]+\.[a-z]{2,}(:\d+)?(\/\S*)?\s*$/i.test(field.text)) field.text = ""
        }
    }
    function close() { visible = false; closed() }
    function fill(url) { field.text = url; submit() }       // `reader add URL` with the window open
    function submit() { error = ""; app.store.add(field.text) }

    Connections {
        target: root.app.store
        function onAdded(feed) { if (root.visible) root.close() }
        function onAddFailed(message) { root.error = message }
    }
    onOutsideTapped: if (!app.store.adding) close()

    Row {
        width: parent.width
        Text { anchors.verticalCenter: parent.verticalCenter; width: parent.width - escHint.width; text: "Add a feed"; color: c.title; font.family: c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
        KeyCap { id: escHint; anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "esc"; tint: root.c.faint }
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small
        text: "Paste a feed's address, or a site's: Reader finds its feed."
    }
    Rectangle {
        width: parent.width; height: 40; radius: 8
        color: Qt.rgba(1, 1, 1, 0.05)
        border.color: field.activeFocus ? Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.5) : c.line
        Text {
            id: glyph
            anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("rss"); font.family: Icons.family; font.pixelSize: 15; color: c.dim
        }
        TextInput {
            id: field
            anchors.left: glyph.right; anchors.leftMargin: 12; anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            clip: true
            readOnly: root.app.store.adding
            font.family: c.font; font.pixelSize: Theme.size.body; color: c.title
            selectionColor: c.textSel; selectedTextColor: c.textSelText
            Keys.onPressed: e => {
                if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { root.submit(); e.accepted = true }
                else if (e.key === Qt.Key_Escape) { if (!root.app.store.adding) root.close(); e.accepted = true }
            }
            Text {
                visible: !field.text
                text: "example.com/feed"
                font: field.font; color: c.faint
            }
        }
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
        visible: text !== ""
        text: root.app.store.adding ? "Looking for the feed…" : root.error
        color: root.app.store.adding ? c.dim : c.danger
        font.family: c.font; font.pixelSize: Theme.size.small
    }
    AppKeyAction {
        c: root.c; keys: "⏎"; label: "Add"; color: c.primary; hoverColor: c.title
        onClicked: root.submit()
    }
    Text {
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
        text: "From another reader: export its feeds as OPML, then reader import FILE.opml in a terminal."
    }
}
