import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Chat's sidebar (#5147): the channels in one list, whatever network each is on, then the conversations with one
// person, each group under a heading of the kit's (AppNavSection, as Tasks' Projects) that shows only while the group
// has rows, so an empty one takes no room at all (#5191). "Private", not "Direct": IRC's own word for them (a private
// message), and the services (ChanServ, SASLServ) that talk there aren't people one writes to directly. No servers: a
// network's name shows small only beside a channel whose name another shares. Find a channel is the + at the title.
// The keys go through Store's order, the rows alone, so they never land on a heading.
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
    // The rows begin with a heading (Channels or Private), whose room over its capitals is a gap of its own: the column
    // starts that much higher, so the lists sit as near the title as Tasks' rows do (Jari, #5191)
    contentTop: headerHeight + 13 - 16
    titleItems: [
        AppIconButton {
            c: root.c; glyph: "plus"; tip: "Find a channel"; keys: "/"; tipAlign: "right"
            onClicked: root.find()
        }
    ]

    AppNavSection {
        visible: root.chat.channels.length > 0
        c: root.c
        text: "Channels"
    }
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
    AppNavSection {
        visible: root.chat.conversations.length > 0
        c: root.c
        text: "Private"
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
