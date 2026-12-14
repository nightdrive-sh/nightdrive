import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Chat's sidebar (#5147): the channels in one list, whatever network each is on, then a small divider and the
// conversations with one person. No servers: a network's name shows small only beside a channel whose name another
// shares. With no conversations yet, the divider isn't there either. Find a channel is the + at the title.
AppSidebar {
    id: root
    required property QtObject store
    required property QtObject chat
    property bool active: false          // the keyboard is here
    property bool onePane: false
    signal opened(string id)             // a click: that conversation, the keys to its field
    signal find()
    signal rowMenu(Item anchor, string id)
    title: "Chat"
    titleSize: 19                        // as every app's logo (Files, Deck, Calendar …)
    titleItems: [
        AppIconButton {
            c: root.c; glyph: "plus"; tip: "Find a channel"; keys: "/"; tipAlign: "right"
            onClicked: root.find()
        }
    ]

    Repeater {
        model: root.chat.channels
        ChatRow {
            id: crow
            required property var modelData
            c: root.c
            name: modelData.name.replace(/^#/, "")
            network: root.store.shared(modelData.name) ? modelData.networkName : ""
            readonly property int rev: root.chat.revision
            unread: rev, root.chat.unread(modelData.id)
            mentions: rev, root.chat.mentions(modelData.id)
            selected: root.store.picked === modelData.id && root.store.view === "conv"
            active: root.active
            onClicked: root.opened(modelData.id)
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.rowMenu(crow, crow.modelData.id) }
        }
    }
    // The divider: the conversations with one person under it
    Rectangle {
        visible: root.chat.conversations.length > 0
        Layout.fillWidth: true
        Layout.leftMargin: 26; Layout.rightMargin: 26
        Layout.topMargin: 10; Layout.bottomMargin: 10
        implicitHeight: 1
        color: root.c.divider
    }
    Repeater {
        model: root.chat.conversations
        ChatRow {
            id: prow
            required property var modelData
            c: root.c
            person: true
            here: modelData.here
            name: modelData.nick
            readonly property int rev: root.chat.revision
            unread: rev, root.chat.unread(modelData.id)
            mentions: rev, root.chat.mentions(modelData.id)
            selected: root.store.picked === modelData.id && root.store.view === "conv"
            active: root.active
            onClicked: root.opened(modelData.id)
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.rowMenu(prow, prow.modelData.id) }
        }
    }
    Item { Layout.fillHeight: true }
}
