import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Nick.js" as Nick

// Who is in the channel (#5147), on the window's right until closed (the header's Users, w): those here first, the ones away quieter
// under them. A click on a name: Message, which opens a conversation with that person. Its top right corner, where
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
    readonly property int hereCount: people.filter(p => p.here).length
    // Those here first, with no heading of their own (Jari, #5181: the panel's name says it); a heading before those away
    readonly property int inset: 28         // the name's and the rows' left edge: the sidebar's rows' text (Jari, #5181)
    readonly property var rows: {
        const here = people.filter(p => p.here), away = people.filter(p => !p.here)
        return here.concat(away.length ? [{ head: "Away" }] : [], away)
    }

    Rectangle { width: 1; height: parent.height; color: root.c.divider; visible: !root.onePane }

    ColumnLayout {
        anchors.fill: parent
        anchors.topMargin: root.c.top - 4
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: root.inset; Layout.rightMargin: 60
            spacing: 8
            Text {
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: "Users"
                textFormat: Text.PlainText
                font.family: root.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            // No ✕ (Jari, #5182): the header's Users button and w close it; one pane at a time, ← back
            AppIconButton {
                visible: root.onePane
                c: root.c; glyph: "arrow-left"; tip: "Back"; keys: "w"; tipAlign: "right"
                onClicked: root.closed()
            }
        }
        Text {
            Layout.leftMargin: root.inset
            Layout.topMargin: 4
            text: root.total > root.people.length ? root.total + " people in the channel" : root.hereCount + " here"
            textFormat: Text.PlainText
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.faint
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
                    height: modelData.head ? 32 : 30
                    Text {
                        visible: !!row.modelData.head
                        x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 6
                        text: (row.modelData.head || "").toUpperCase()
                        font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                        font.letterSpacing: 0.6
                        color: root.c.faint
                    }
                    radius: 7
                    color: hover.hovered && !modelData.head ? root.c.hover : "transparent"
                    Rectangle {
                        visible: !row.modelData.head
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        width: 7; height: 7; radius: 3.5
                        color: row.modelData.here ? root.c.ok : "transparent"
                        border.color: row.modelData.here ? root.c.ok : root.c.faint; border.width: 1
                    }
                    Text {
                        id: name
                        visible: !row.modelData.head
                        x: 30; anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText
                        text: row.modelData.nick || ""
                        font.family: root.c.font; font.pixelSize: Theme.size.body
                        color: row.modelData.here ? Nick.color(row.modelData.nick || "") : root.c.faint
                    }
                    HoverHandler { id: hover; enabled: !row.modelData.head; cursorShape: Qt.PointingHandCursor }
                    TapHandler { enabled: !row.modelData.head; onTapped: root.nickClicked(name, row.modelData.nick) }
                }
            }
        }
    }
}
