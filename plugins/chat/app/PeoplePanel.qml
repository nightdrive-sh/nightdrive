import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "People.js" as People

// Who is in the channel (#5147), on the window's right until closed (the header's Users, w), in groups after Rolle's Lobby
// (#5202, People.js): Ops, Talking now, Earlier today, Here and Away (quieter), each with its count, and beside each name
// how long since they last spoke there, and what they say of themselves (their realname, #5220: asked once the panel
// shows the channel, hidden where it is only their name). A click on a name: its menu (Message; an operator's rows, #5205). Its top right corner, where
// Claude's robot goes, stays free: ✕ is at the heading's left of it.
Rectangle {
    id: root
    required property QtObject c
    required property QtObject chat
    property string channelId: ""
    property int total: 0                 // the channel's own count: more than the names known here
    property bool onePane: false
    signal closed()
    signal nickClicked(Item anchor, string nick)
    color: c.raised
    readonly property var people: (chat.revision, chat.people(channelId))
    readonly property string network: channelId.split("/")[0]
    // Once its names have come: chatd is on the network then (a first start's channel is shown before chatd has started)
    property string askedFor: ""
    function askRealnames() {
        const l = chat.log ? chat.log[channelId] : null
        if (!visible || !l || !people.length || askedFor === channelId) return
        askedFor = channelId
        chat.wantRealnames(l.network, l.target)
    }
    onPeopleChanged: askRealnames()
    onVisibleChanged: askRealnames()
    readonly property int hereCount: people.filter(p => p.here).length
    readonly property int inset: 28         // the name's and the rows' left edge: the sidebar's rows' text (Jari, #5181)
    // Every group has its heading now, those here too (Jari, #5202, in place of #5181's none)
    readonly property var rows: (chat.revision, People.rows(people, chat.messages(channelId), now, chat.me))
    // The times move on without a new line: "now" turns "1 min" while the panel is open
    property real now: Date.now()
    Timer {
        interval: 30000; repeat: true; running: root.visible
        triggeredOnStart: true
        onTriggered: root.now = Date.now()
    }

    Rectangle { width: 1; height: parent.height; color: root.c.divider; visible: !root.onePane }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: root.c.top - 4
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            // The count's right edge on the rows' times' (Chat has no robot's corner to keep free, #5182)
            Layout.leftMargin: root.inset; Layout.rightMargin: 20
            spacing: 8
            Text {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: "Users"
                textFormat: Text.PlainText
                font.family: root.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            // How many: a quiet rounded count at the heading's right (Jari, #5202), in place of a line under it. The
            // channel's own count when it has more than the names known here, else those here; the tip says which
            Rectangle {
                id: count
                visible: countText.text !== "0"
                Layout.alignment: Qt.AlignVCenter
                implicitWidth: Math.max(22, countText.implicitWidth + 14); implicitHeight: 20
                radius: 10
                color: root.c.hover
                Text {
                    id: countText
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: (root.total > root.people.length ? root.total : root.hereCount).toLocaleString(Qt.locale(), "f", 0)
                    font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                    font.features: { "tnum": 1 }
                    color: root.c.dim
                }
                HoverHandler { id: countHover }
                Tip {
                    c: root.c; hovered: countHover.hovered
                    x: parent.width - width; y: parent.height + 8
                    text: root.total > root.people.length ? root.total + " people in the channel" : root.hereCount + " here"
                }
            }
            // No ✕ (Jari, #5182): the header's Users button and w close it; one pane at a time, ← back
            AppIconButton {
                visible: root.onePane
                c: root.c; glyph: "arrow-left"; tip: "Back"; keys: "w"; tipAlign: "right"
                onClicked: root.closed()
            }
        }
        ListView {
            id: list
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.topMargin: 14
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: root.rows
            // In an Item: a vertical ListView puts each delegate at its left edge, so the row's x is its place inside
            delegate: Item {
                id: slot
                required property var modelData
                width: list.width
                height: row.height
                Rectangle {
                    id: row
                    readonly property var modelData: slot.modelData
                    x: root.inset - 12; width: parent.width - x - 8
                    height: 32
                    Text {
                        visible: !!row.modelData.head
                        x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 6
                        text: row.modelData.head ? row.modelData.head.toUpperCase() + " · " + row.modelData.count : ""
                        // The sidebar's headings' (AppNavSection: CHANNELS), so both sides read alike (Jari, #5202)
                        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold
                        font.letterSpacing: 1.1
                        color: root.c.faint
                    }
                    radius: 7
                    color: hover.hovered && !modelData.head ? root.c.hover : "transparent"
                    // No here/away dot (Jari, #5206): the group headings say it, and Away's names are quieter. The
                    // name starts at the sidebar's text edge, where an avatar would go (#5201)
                    Text {
                        id: name
                        visible: !row.modelData.head
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, ago.x - x - 8)
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        text: row.modelData.nick || ""
                        // The sidebar's rows' size (ChatRow), so both sides match (Jari, #5206)
                        font.family: root.c.font; font.pixelSize: Theme.size.text
                        // The sidebar's text colour, not each name's own (Jari, #5206): a list of colours read as
                        // meaning something; a name's colour stays on its avatar and name in the conversation
                        color: row.modelData.here ? root.c.text : root.c.faint
                    }
                    // Their realname, quiet after the name, cut where the time begins (#5220)
                    Text {
                        visible: !row.modelData.head && text !== ""
                        anchors.left: name.right; anchors.leftMargin: 8
                        anchors.right: ago.left; anchors.rightMargin: 8
                        anchors.baseline: name.baseline
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        text: row.modelData.head ? "" : (root.chat.revision, root.chat.realname(root.network, row.modelData.nick))
                        font.family: root.c.font; font.pixelSize: Theme.size.small
                        color: root.c.faint
                    }
                    // How long since they last spoke here: now, 5 min, 2h, yesterday ("" when not in the lines Chat has)
                    Text {
                        id: ago
                        visible: !row.modelData.head
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText
                        text: row.modelData.ago || ""
                        font.family: root.c.font; font.pixelSize: Theme.size.small
                        color: root.c.faint
                    }
                    HoverHandler { id: hover; enabled: !row.modelData.head; cursorShape: Qt.PointingHandCursor }
                    // A right click too (#5205): the same menu, as a list's row has one
                    TapHandler { enabled: !row.modelData.head; acceptedButtons: Qt.LeftButton | Qt.RightButton
                                 onTapped: root.nickClicked(name, row.modelData.nick) }
                }
            }
        }
    }
}
