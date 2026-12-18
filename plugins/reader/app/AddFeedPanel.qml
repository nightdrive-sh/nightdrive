import QtQuick
import qs
import qs.kit

// Adding a feed (⌘N, ⌘V, the + button, the empty front page's Add a feed): paste a feed's address or just the site's,
// and Reader finds its feed (lib/reader.py add). What the clipboard holds is pasted in at once when it looks like an
// address. Laid out as the kit's AppPrompt (a demibold heading, a big field, the answers as large pills with their keys),
// as the other apps' panels are; its own, as it waits for the feed to be found and says what went wrong.
AppPanel {
    id: root
    required property var app           // the window: store
    signal closed()
    visible: false
    cardWidth: Math.min(560, width - 80)
    cardTop: 0.22
    padX: width < 480 ? 20 : 32
    padY: 32
    footerGap: 10
    spacing: 14

    property string error: ""
    readonly property bool adding: app.store.adding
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
    function submit() { if (!adding && field.text.trim()) { error = ""; app.store.add(field.text) } }

    Connections {
        target: root.app.store
        function onAdded(feed) { if (root.visible) root.close() }
        function onAddFailed(message) { root.error = message }
    }
    onOutsideTapped: if (!adding) close()

    Text {
        width: parent.width
        textFormat: Text.PlainText
        text: "Add a feed"
        font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        color: root.c.title
    }
    Rectangle {
        width: parent.width
        height: 40
        radius: 8
        color: "transparent"
        border.color: field.activeFocus ? root.c.primary : root.c.line
        TextInput {
            id: field
            anchors.fill: parent
            anchors.leftMargin: 12; anchors.rightMargin: 12
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            selectByMouse: true
            readOnly: root.adding
            font.family: root.c.font; font.pixelSize: Theme.size.lead
            color: root.c.title
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            Keys.onPressed: e => {
                if (TextKeys.key(e, field)) return
                if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (!e.isAutoRepeat) root.submit() }
                else if (e.key === Qt.Key_Escape) { if (!root.adding) root.close() }
                else return
                e.accepted = true
            }
            Text {
                visible: !field.text
                anchors.verticalCenter: parent.verticalCenter
                text: "example.com/feed"
                font: field.font; color: root.c.faint
            }
        }
    }
    Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: root.adding ? "Looking for the feed…"
            : root.error || "A feed's address, or a site's: Reader finds its feed. From another reader, export its feeds as OPML and run reader import FILE.opml in a terminal."
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.error && !root.adding ? root.c.danger : root.c.dim
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true; glyph: "rss"; label: "Add"; cap: "⏎"
            busy: root.adding; busySignal: true
            onClicked: root.submit()
        }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: if (!root.adding) root.close() }
    }
}
