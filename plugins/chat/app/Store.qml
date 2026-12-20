import QtQuick

// What the window shows (#5147), over the connection (FakeChat now, the real one later): the sidebar's rows in their
// order (the channels, then the conversations with one person), which is open, and whether the main pane is a
// conversation or the channel search.
QtObject {
    id: root
    required property QtObject chat
    property string picked: ""          // the row open: a channel's or a person's id
    property string view: "conv"        // conv: the one picked; find: the channel search; search: its messages (#5534)
    // A conversation with one person as a phone's messages (bubbles) or the same as a channel (lines): to compare
    property string personLook: "bubbles"

    // The channels, then the people: one list for the keys, which the sidebar draws under a heading each
    readonly property var rows: chat.channels.map(c => ({ id: c.id, person: false }))
        .concat(chat.conversations.map(c => ({ id: c.id, person: true })))
    readonly property int index: rows.findIndex(r => r.id === picked)
    readonly property var channel: chat.channels.find(c => c.id === picked) || null
    readonly property var conversation: chat.conversations.find(c => c.id === picked) || null
    readonly property bool isPerson: conversation !== null

    // A name two channels share shows its network small (#linux on two networks)
    function shared(name) { return chat.channels.filter(c => c.name.toLowerCase() === name.toLowerCase()).length > 1 }

    function pick(id) {
        picked = id
        view = "conv"
    }
    function pickAt(i) {
        if (!rows.length) return
        pick(rows[Math.max(0, Math.min(rows.length - 1, i))].id)
    }
    // Left the open one: the row that came after it, else the one before
    function gone(i) { if (rows.length) pickAt(Math.min(i, rows.length - 1)); else picked = "" }
}
