import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "ChannelName.js" as ChannelName
import "FindOrder.js" as FindOrder

// Find a channel (#5147): one field, and the channels of every network the app knows under it, the biggest first,
// each with what it is about and how many are there; the network only small, at the right. A channel already joined
// says so, and opens.
// #5197: "hyprland" found nothing and offered only Add a server…, which asked for know-how at once. Now the word typed
// is a channel's name too, on top: joined if it is there, made if not (one is then its operator; chatd says so in the
// channel). On the networks one is on (Libera before any), unless a channel of exactly that name is among the found.
// One of exactly that name found on another network comes first and takes Enter, the start a line under it (#5223).
// Last, Other networks…: the networks Chat knows that one isn't on, each with what it is; picking one looks at its
// channels alone (lookAt), the name typed then started there. A server of one's own (host:port) only at their end;
// one added has ⋯ (or d on its row) to remove it (#5200).
Item {
    id: root
    required property QtObject c
    required property QtObject chat
    property bool onePane: false
    property int current: 0
    property string page: "find"        // or "networks": Other networks
    property string onNet: ""           // looking at one network's channels (picked in Other networks)
    readonly property alias searchField: field
    readonly property var found: page === "find" ? chat.search(field.text, onNet) : []
    readonly property var typed: ChannelName.parse(field.text)
    readonly property var starts: {
        const t = typed
        if (page !== "find" || !t || !t.name) return []
        const low = t.name.toLowerCase()
        const first = chat.nets.libera ? "libera" : Object.keys(chat.nets)[0]
        // The network one has most channels on first, in a row of two lines; the others' a line each under it
        const most = n => chat.channels.filter(ch => ch.network === n).length
        const mine = chat.mine.slice().sort((a, b) => most(b) - most(a))
        const nets = onNet ? [onNet] : mine.length ? mine : first ? [first] : []
        return nets.filter(n => !found.some(r => r.network === n && r.name.toLowerCase() === low)).map((n, i) => {
            const joined = chat.channels.some(ch => ch.id === chat.idOf(n, t.name))
            return { kind: i ? "also" : "start", network: n, networkName: chat.networkName(n), name: t.name, joined: joined,
                     topic: t.why ? t.why + ": " + t.name + " on " + chat.networkName(n)
                          : joined ? "On " + chat.networkName(n) : "Join it on " + chat.networkName(n) + ", or start it if no one is there" }
        })
    }
    // networks.json's order, one's own servers after
    readonly property var others: {
        const l = Object.keys(chat.nets).filter(k => chat.mine.indexOf(k) < 0)
            .map(k => Object.assign({ kind: "network", network: k }, chat.nets[k]))
        return l.filter(n => !n.own).concat(l.filter(n => n.own))
    }
    // A channel of exactly the name typed, found on any network, first (#5223, FindOrder.js)
    readonly property var order: FindOrder.arrange(field.text, typed && typed.name || "", starts, found)
    readonly property var rows: page === "networks" ? others.concat([{ kind: "server" }])
                                                    : order.rows.concat(onNet ? [] : [{ kind: "more" }])
    readonly property int count: rows.length
    // Where Enter goes as one types: a channel found of exactly that name; the biggest whose name has the word; the
    // name to join or start (FindOrder.js)
    function firstPick() { return order.first }
    signal picked(var channel)
    signal addServer()
    signal serverMenu(Item anchor, string network)
    signal removeServer(string network)
    signal back()
    signal aside()                       // Tab: the keys to the sidebar, this staying open beside it
    function focusField() { if (page === "networks") pageKeys.forceActiveFocus(); else field.forceActiveFocus() }
    function reset() { page = "find"; onNet = ""; field.text = ""; current = 0; list.positionViewAtBeginning() }
    // A network picked, or a server of one's own just added: its channels, the field for a name to look for or start
    function lookAt(net) { page = "find"; onNet = net; field.text = ""; current = 0; focusField() }
    function choose(i) {
        const r = rows[i]
        if (!r) return
        if (r.kind === "more") { page = "networks"; field.text = ""; current = 0 }
        else if (r.kind === "network") lookAt(r.network)
        else if (r.kind === "server") addServer()
        else picked(r)
    }
    // Esc: back a page (a network looked at, Other networks), then out
    function up() {
        if (onNet) { onNet = ""; page = "networks"; field.text = ""; current = 0 }
        else if (page === "networks") { page = "find"; current = 0 }
        else back()
    }
    function step(d) { current = Math.max(0, Math.min(count - 1, current + d)); list.positionViewAtIndex(current, ListView.Contain) }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        AppPageHeader {
            Layout.fillWidth: true
            c: root.c
            title: root.onNet ? root.chat.networkName(root.onNet) : root.page === "networks" ? "Other networks" : "Find a channel"
            subtitle: root.onNet ? (root.chat.nets[root.onNet] || {}).about || "Its channels, and a name of your own to start"
                    : root.page === "networks" ? "Each has channels of its own. Pick one to see them."
                    : root.chat.directoryNote || "Places to talk about something. Join one to read along and write."
            AppHeaderButton {
                visible: root.onePane || root.page !== "find" || root.onNet !== ""
                c: root.c; glyph: "arrow-left"; tip: "Back"; keys: "Esc"
                onClicked: root.up()
            }
        }
        Rectangle {
            visible: root.page === "find"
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
                placeholder: root.onNet ? "Search " + root.chat.networkName(root.onNet) + ", or a name to start"
                                        : "Search by name or topic, or a name to start"
                onEdited: root.current = root.firstPick()
                onDownPressed: root.step(1)
                onReturnPressed: root.choose(root.current)
                onEscapePressed: root.up()
                keyFilter: e => {
                    if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { root.aside(); e.accepted = true }
                    else if (e.key === Qt.Key_Up) { root.step(-1); e.accepted = true }
                    else if (e.key === Qt.Key_PageDown) { root.step(8); e.accepted = true }
                    else if (e.key === Qt.Key_PageUp) { root.step(-8); e.accepted = true }
                }
            }
        }
        // Other networks has no field: its keys here (the field, hidden, has none)
        Item {
            id: pageKeys
            Keys.onPressed: e => {
                if (root.page !== "networks") return
                if (e.key === Qt.Key_Down || e.key === Qt.Key_J) root.step(1)
                else if (e.key === Qt.Key_Up || e.key === Qt.Key_K) root.step(-1)
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) root.choose(root.current)
                else if ((e.key === Qt.Key_D || e.key === Qt.Key_Delete) && (root.rows[root.current] || {}).own)
                    root.removeServer(root.rows[root.current].network)
                else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) root.aside()
                else if (e.key === Qt.Key_Escape || e.key === Qt.Key_H || e.key === Qt.Key_Left) root.up()
                else return
                e.accepted = true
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
            model: root.rows
            delegate: FindRow {
                width: list.width
                c: root.c
                selected: index === root.current
                onChosen: i => { root.current = i; root.choose(i) }
                onMore: (anchor, i) => { root.current = i; root.serverMenu(anchor, root.rows[i].network) }
            }
        }
    }
    // A network whose channels didn't come (not answered yet, or none listed): what can be done all the same
    Text {
        visible: root.onNet !== "" && root.count === 0
        x: root.c.pad + 16; y: list.y + 24
        width: root.width - 2 * x
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: "No channels listed from " + root.chat.networkName(root.onNet) + " yet. Type a channel's name to join it, or to start it if no one is there."
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.c.dim
    }
    // A network looked at that is gone (removed here or on another computer): back to Other networks
    Connections {
        target: root.chat
        function onNetsChanged() {
            if (root.onNet && !root.chat.nets[root.onNet]) root.up()
            root.current = Math.max(0, Math.min(root.count - 1, root.current))
        }
    }
    onPageChanged: {
        list.positionViewAtBeginning()
        if (page === "networks") pageKeys.forceActiveFocus(); else Qt.callLater(focusField)
    }
}
