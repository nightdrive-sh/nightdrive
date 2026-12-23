import QtQuick
import qs.kit
import "Jump.js" as Jump

// ⌘K (#5208), on the kit's AppGoTo: the channels and conversations with one person, the unread first, then the most
// recent (Jump.js). A name joined nowhere leads to Find a channel with it.
AppGoTo {
    id: root
    required property QtObject chat
    required property QtObject store
    signal went(string id)
    signal find(string text)

    placeholder: "Go to a channel or a person"
    typed: q => Jump.finding(q, items)
    onPicked: item => item.find !== undefined ? find(item.find) : went(item.id)
    places: () => {
        const last = id => {
            const m = chat.messages(id)
            for (let i = m.length - 1; i >= 0; i--) if (m[i].kind === "msg" || m[i].kind === "action") return m[i].time || ""
            return ""
        }
        const one = (x, person) => ({ id: x.id, name: person ? x.nick : x.name, person: person, networkName: x.networkName,
                                      unread: chat.unread(x.id), mentions: chat.mentions(x.id), last: last(x.id) })
        const convs = chat.channels.map(x => one(x, false)).concat(chat.conversations.map(x => one(x, true)))
        return Jump.rows(convs, store.picked).map(r => Object.assign(r, r.loud ? { detailTint: c.primary } : {}))
    }
}
