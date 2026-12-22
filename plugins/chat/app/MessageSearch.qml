import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Found.js" as Found
import "Lines.js" as Lines
import "Nick.js" as Nick

// The open channel's or conversation's messages searched (#5534, ⌘F in it): a field, and under it the messages with
// the words, newest first, each with who wrote it, when, and the words marked. soju searches everything it keeps, the
// lines never loaded into the window too (backend/search.py). ⏎ or a click shows the message in the conversation,
// highlighted; Esc goes back without one.
Item {
    id: root
    required property QtObject c
    required property QtObject chat
    required property QtObject store
    property bool onePane: false
    property int current: 0
    readonly property alias searchField: field
    readonly property var ch: store.channel
    readonly property var person: store.conversation
    readonly property string where: person ? person.nick : ch ? ch.name : ""
    // This conversation's answer to what is typed now (an earlier one's, or another conversation's, isn't shown)
    readonly property var found: chat.found.id === store.picked && chat.found.text === field.text.trim() ? chat.found : null
    readonly property var hits: found ? found.lines : []
    signal picked(var hit)
    signal back()
    signal aside()                       // Tab: the keys to the sidebar, this staying open beside it
    function focusField() { field.forceActiveFocus() }
    function reset() { field.text = ""; current = 0; list.positionViewAtBeginning() }
    function choose(i) { if (hits[i]) picked(hits[i]) }
    function step(d) { current = Math.max(0, Math.min(hits.length - 1, current + d)); list.positionViewAtIndex(current, ListView.Contain) }
    // Asked as one stops typing: each letter would be a search of soju's whole history
    Timer { id: soon; interval: 250; onTriggered: root.chat.searchMessages(root.store.picked, field.text) }
    onHitsChanged: current = Math.max(0, Math.min(hits.length - 1, current))
    // Today's at their time, older ones with their day
    function when(t) {
        const d = new Date(t)
        return Lines.sameDay(d, new Date()) ? Regional.format(d, "time") : Regional.format(d, "day") + "  " + Regional.format(d, "time")
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        AppPageHeader {
            Layout.fillWidth: true
            c: root.c
            title: "Search " + root.where
            subtitle: "Every message kept here, the earlier ones too, newest first"
            AppHeaderButton {
                c: root.c; glyph: "arrow-left"; tip: "Back to " + root.where; keys: "Esc"
                onClicked: root.back()
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.leftMargin: root.c.pad + 2; Layout.rightMargin: root.c.pad + 2
            Layout.topMargin: 18
            implicitHeight: 42
            radius: 10
            color: root.c.raised
            AppSearchField {
                id: field
                anchors.fill: parent
                anchors.leftMargin: 14; anchors.rightMargin: 14
                c: root.c
                placeholder: "Words in " + root.where + "'s messages"
                onEdited: { root.current = 0; soon.restart() }
                onDownPressed: root.step(1)
                onReturnPressed: { if (soon.running) { soon.stop(); root.chat.searchMessages(root.store.picked, field.text) } else root.choose(root.current) }
                onEscapePressed: root.back()
                keyFilter: e => {
                    if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { root.aside(); e.accepted = true }
                    else if (e.key === Qt.Key_Up) { root.step(-1); e.accepted = true }
                    else if (e.key === Qt.Key_PageDown) { root.step(8); e.accepted = true }
                    else if (e.key === Qt.Key_PageUp) { root.step(-8); e.accepted = true }
                }
            }
        }
        ListView {
            id: list
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.topMargin: 10
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: root.hits
            delegate: Item {
                id: slot
                required property var modelData
                required property int index
                width: list.width
                height: row.height + 2
                AppRow {
                    id: row
                    c: root.c
                    x: root.c.pad + 2
                    width: slot.width - x - root.c.pad - 2
                    height: body.y + body.height + 12
                    selected: slot.index === root.current
                    TapHandler { onTapped: { root.current = slot.index; root.choose(slot.index) } }
                    Rectangle {
                        id: avatar
                        x: 14; y: 12
                        width: 28; height: 28; radius: 14
                        color: slot.modelData.from === root.chat.me ? root.c.raised : Nick.color(slot.modelData.from)
                        Text {
                            anchors.centerIn: parent
                            textFormat: Text.PlainText
                            text: Nick.initials(slot.modelData.from)
                            font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold
                            color: slot.modelData.from === root.chat.me ? root.c.title : root.c.solid
                        }
                    }
                    Text {
                        id: who
                        x: avatar.x + avatar.width + 12; y: 12
                        textFormat: Text.PlainText
                        text: slot.modelData.from
                        font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                        color: root.c.title
                    }
                    Text {
                        anchors.baseline: who.baseline
                        anchors.left: who.right; anchors.leftMargin: 10
                        textFormat: Text.PlainText
                        text: root.when(slot.modelData.time)
                        font.family: root.c.font; font.pixelSize: Theme.size.caption
                        color: root.c.faint
                    }
                    Text {
                        id: body
                        x: who.x; y: who.y + who.height + 3
                        width: row.width - x - 16
                        wrapMode: Text.Wrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        // StyledText of Found.marked: the message's own text escaped, only the words made bold
                        textFormat: Text.StyledText
                        text: (slot.modelData.kind === "action" ? "* " : "") + Found.marked(slot.modelData.text, field.text, String(root.c.primary))
                        font.family: root.c.font; font.pixelSize: Theme.size.text
                        color: root.c.text
                    }
                }
            }
        }
    }
    // Nothing yet, nothing found, or why not
    Text {
        visible: root.hits.length === 0
        x: root.c.pad + 16; y: list.y + 24
        width: root.width - 2 * x
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: !field.text.trim() ? "Type a word: every message soju keeps in " + root.where + " is searched, the ones you haven't scrolled back to too."
            : !root.found || root.found.busy ? "Searching…"
            : root.found.error ? "Couldn't search: " + root.found.error
            : "No message in " + root.where + " has “" + field.text.trim() + "”."
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.c.dim
    }
}
