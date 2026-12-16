import QtQuick
import Quickshell
import Quickshell.Io
import qs

// Chat's menu, from the top bar's speech bubble (#5280): the channels, then the conversations with one person, as
// Chat's watcher (backend/watch.py) knows them from soju, with Chat's window closed too. A row whose mentions or
// private lines wait unseen comes first with their count in red (they are what put the bar's dot); one with only
// ordinary lines unread follows, white and demibold with its glyph in the theme's colour and its count in a pill, and
// the read ones are dim, as the window's sidebar has them (#5296). A click opens Chat at it (`chat open NETWORK
// TARGET`), the header's Open the window. What isn't connected (soju stopped, the Hub out of reach, a network down) is
// said above the rows. The file is the watcher's, read as it changes: nothing is worked out here but how to show it.
Column {
    id: m
    width: parent ? parent.width : 340
    spacing: 8
    signal close()
    readonly property int preferredWidth: 340

    readonly property string chat: Qt.resolvedUrl("bin/chat").toString().replace(/^file:\/\//, "")
    property var st: null       // unseen.json: {state, why, hub, unseen, networks, conversations}
    property bool loaded: false

    FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/nightdrive/chat/unseen.json"
        watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: { try { m.st = JSON.parse(text()) } catch (e) { /* half written: the next change brings it whole */ } m.loaded = true }
        onLoadFailed: { m.st = null; m.loaded = true }
    }

    readonly property var rows: st ? st.conversations || [] : []
    readonly property var channels: rows.filter(r => !r.private)
    readonly property var people: rows.filter(r => r.private)
    // A network's name beside each row only where the rows are on more than one, as the sidebar tells two apart
    readonly property bool manyNets: rows.some(r => r.network !== rows[0].network)
    // Networks soju isn't connected to now, of those that have rows here
    readonly property var down: st && st.state === "ok"
        ? (st.networks || []).filter(n => n.state && n.state !== "connected" && rows.some(r => r.network === n.network)) : []

    function open(args) { Quickshell.execDetached([m.chat].concat(args)); m.close() }

    readonly property string note: {
        if (!loaded) return ""
        if (!st) return "Not following Chat yet: its watcher hasn't run (chat enable-watch starts it)."
        if (st.state === "off") return "Not connected while Chat's connection (soju) is stopped: opening Chat starts it. What's here is from before."
        if (st.state === "unreachable")
            return (st.hub ? "Can't reach Chat on your Hub" : "Can't reach Chat's connection (soju)") + (st.why ? ": " + st.why : "") + ". Trying again."
        if (st.state === "stopped") return "Chat's watcher has stopped, so this may be out of date."
        if (st.state === "starting") return "Connecting…"
        if (down.length) return "Not connected to " + down.map(n => n.name).join(", ") + " now: trying again."
            + (down.length === 1 && down[0].error ? " (" + down[0].error + ")" : "")
        if (!rows.length) return "No channels or conversations yet: Find a channel in Chat joins one."
        return ""
    }

    MenuHeader {
        width: parent.width
        title: "Chat"
        subtitle: m.st && m.st.unseen ? m.st.unseen + " unseen" : ""
        action: "Open"
        onActionClicked: m.open([])
    }

    MenuNote {
        visible: text !== ""        // an empty one still takes the column's spacing
        width: parent.width
        variant: m.st && (m.st.state === "unreachable" || m.st.state === "stopped") || m.down.length ? "warning" : "dim"
        text: m.note
    }

    Component {
        id: rowView
        MenuRow {
            id: row
            required property var modelData
            readonly property int unseen: modelData.unseen || 0
            readonly property bool unread: (modelData.unread || 0) > 0
            width: m.width
            icon: modelData.private ? "user" : "hash"
            iconColor: unseen || unread ? Theme.primary : Theme.dim
            onClicked: m.open(["open", modelData.network, modelData.target])

            // Its own name in place of MenuRow's label: white and demibold for unread or unseen (Bold was a touch
            // heavy), dim for read, with the unread count in a pill of the theme's colour right after it (#5296). Plain
            // text: a channel's or a person's name is someone else's, never markup
            Row {
                anchors { left: parent.left; leftMargin: 30; right: tail.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 8
                Text {
                    id: nameText
                    anchors.verticalCenter: parent.verticalCenter
                    // A long name gives way to the pill, never under it
                    width: Math.min(implicitWidth, parent.width - (pill.visible ? pill.width + parent.spacing : 0))
                    textFormat: Text.PlainText
                    // A channel without its leading #, which the icon says, as the window's sidebar has it (#5307):
                    // one # only, so ##x shows #x and &x stays whole
                    text: row.modelData.private ? row.modelData.target : row.modelData.target.replace(/^#/, "")
                    elide: Text.ElideRight
                    color: row.unseen || row.unread ? Theme.title : Theme.dim
                    font { family: Theme.font; pixelSize: Theme.size.body
                           weight: row.unseen || row.unread ? Theme.weight.demibold : Theme.weight.normal }
                }
                // Only ordinary lines unread: how many. Tinted, not filled, so it doesn't pass for the red badge of
                // mentions and private lines on the right
                Rectangle {
                    id: pill
                    visible: row.unread && !row.unseen
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(22, unreadCount.implicitWidth + 12); height: 18; radius: 9
                    color: Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.28)
                    Text {
                        id: unreadCount
                        anchors.centerIn: parent
                        text: row.modelData.unread > 99 ? "99+" : row.modelData.unread
                        color: Theme.accent
                        font { family: Theme.font; pixelSize: Theme.size.caption; weight: Theme.weight.demibold; features: { "tnum": 1 } }
                    }
                }
            }
            Row {
                id: tail
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 8
                Text {
                    visible: m.manyNets
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: row.modelData.network_name
                    color: Theme.dim
                    font { family: Theme.font; pixelSize: Theme.size.caption }
                }
                // The unseen mentions or private lines: red as the bar's dot they put there
                Rectangle {
                    visible: row.unseen > 0
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(18, count.implicitWidth + 10); height: 18; radius: 9
                    color: Theme.danger
                    Text {
                        id: count
                        anchors.centerIn: parent
                        text: row.unseen > 99 ? "99+" : row.unseen
                        color: Theme.bg
                        font { family: Theme.font; pixelSize: Theme.size.caption; weight: Theme.weight.bold }
                    }
                }
            }
        }
    }

    MenuSection { visible: m.channels.length > 0; title: "Channels" }
    Column {
        width: parent.width
        spacing: 2
        visible: m.channels.length > 0
        Repeater { model: m.channels; delegate: rowView }
    }

    MenuSection { visible: m.people.length > 0; apart: m.channels.length > 0; title: "Private" }
    Column {
        width: parent.width
        spacing: 2
        visible: m.people.length > 0
        Repeater { model: m.people; delegate: rowView }
    }
}
