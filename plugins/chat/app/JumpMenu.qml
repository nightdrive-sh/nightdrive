import QtQuick
import qs.kit
import "Jump.js" as Jump

// ⌘K (#5208): the kit's menu in the window's middle, as Tasks' (plugins/tasks/app/JumpMenu.qml): the channels and
// conversations with one person, the unread first, then the most recent (Jump.js). Typing narrows, ⏎ goes, Esc
// closes; a name joined nowhere leads to Find a channel with it.
Item {
    id: root
    required property QtObject c
    required property QtObject chat
    required property QtObject store
    readonly property bool shown: menu.shown
    signal picked(string id)
    signal find(string text)
    signal closed()

    function jump() {
        const last = id => {
            const m = chat.messages(id)
            for (let i = m.length - 1; i >= 0; i--) if (m[i].kind === "msg" || m[i].kind === "action") return m[i].time || ""
            return ""
        }
        const one = (x, person) => ({ id: x.id, name: person ? x.nick : x.name, person: person, networkName: x.networkName,
                                      unread: chat.unread(x.id), mentions: chat.mentions(x.id), last: last(x.id) })
        const convs = chat.channels.map(x => one(x, false)).concat(chat.conversations.map(x => one(x, true)))
        menu.open(null, Jump.rows(convs, store.picked).map(r => Object.assign(r, r.loud ? { detailTint: c.primary } : {})))
    }

    AppMenu {
        id: menu
        c: root.c
        placeholder: "Go to a channel or a person"
        menuWidth: 360
        typed: q => Jump.finding(q, menu.items)
        onPicked: item => item.find !== undefined ? root.find(item.find) : root.picked(item.id)
        onClosed: root.closed()
    }
}
