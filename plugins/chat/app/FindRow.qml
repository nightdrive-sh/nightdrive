import QtQuick
import qs
import qs.kit

// A row of Find a channel (FindView), by its kind (#5197): a channel found (its name, the topic under, how many are
// there and the network small at the right); start, the name typed to join or start (also: on another network one is
// on, a line); network, one of Other networks
// with what it is, and ⋯ at its right on a server of one's own (Remove, #5200); more (Other networks…) and server (a
// server of one's own…), a line with a mark. In an Item: a
// vertical ListView puts each delegate at its left edge, so the row's margins are its place inside.
Item {
    id: slot
    required property QtObject c
    required property var modelData
    required property int index
    property bool selected: false
    readonly property string kind: modelData.kind || "channel"
    readonly property bool twoLines: kind === "channel" || kind === "start" || kind === "network"
    readonly property bool own: kind === "network" && !!modelData.own
    signal chosen(int index)
    signal more(Item anchor, int index)
    height: row.height + 2

    AppRow {
        id: row
        c: slot.c
        x: slot.c.pad + 2
        width: slot.width - x - slot.c.pad - 2
        height: slot.twoLines ? 62 : 48
        selected: slot.selected
        TapHandler { onTapped: slot.chosen(slot.index) }

        // A mark at the left: the name typed (a hash), a network (a globe), the lines that lead on
        Text {
            id: mark
            visible: slot.kind !== "channel"
            x: 14; anchors.verticalCenter: parent.verticalCenter
            width: visible ? 22 : 0
            text: Icons.g(slot.kind === "start" || slot.kind === "also" ? "hash" : slot.kind === "network" ? "globe"
                          : slot.kind === "more" ? "chevron-right" : "plus")
            font.family: Icons.familyLight; font.pixelSize: 16
            color: slot.kind === "start" ? slot.c.primary : slot.c.dim
        }
        Column {
            x: mark.visible ? mark.x + mark.width + 8 : 14
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - x - (people.visible ? people.width : moreButton.visible ? moreButton.width : 0) - 28
            spacing: 4
            Row {
                spacing: 8
                Text {
                    id: name
                    textFormat: Text.PlainText
                    text: slot.kind === "more" ? "Other networks…"
                        : slot.kind === "server" ? "A server of your own…"
                        : slot.kind === "also" ? slot.modelData.name + " on " + slot.modelData.networkName : slot.modelData.name || ""
                    font.family: slot.c.font
                    font.pixelSize: slot.twoLines ? Theme.size.lead : Theme.size.body
                    font.weight: slot.twoLines ? Theme.weight.medium : Theme.weight.normal
                    color: slot.twoLines ? slot.c.title : slot.c.text
                }
                Text {
                    anchors.baseline: name.baseline
                    textFormat: Text.PlainText
                    text: slot.modelData.joined ? "Joined" : ""
                    font.family: slot.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                    color: slot.c.ok
                }
            }
            Text {
                visible: slot.twoLines
                width: parent.width
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: slot.kind === "start" ? slot.modelData.topic
                    : slot.kind === "network" ? slot.modelData.about || (slot.modelData.own ? "A server you added" : "")
                    : slot.modelData.topic || ""
                font.family: slot.c.font; font.pixelSize: Theme.size.body
                color: slot.c.dim
            }
        }
        AppIconButton {
            id: moreButton
            visible: slot.own
            anchors.right: parent.right; anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            c: slot.c; glyph: "ellipsis"; tip: "More"
            onClicked: slot.more(moreButton, slot.index)
        }
        Column {
            id: people
            visible: slot.kind === "channel"
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            Row {
                anchors.right: parent.right
                spacing: 5
                Text {
                    text: Icons.g("users"); font.family: Icons.familyLight; font.pixelSize: 13
                    color: slot.c.dim; anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    textFormat: Text.PlainText
                    text: slot.modelData.people ? slot.modelData.people.toLocaleString(Qt.locale(), "f", 0) : ""
                    font.family: slot.c.font; font.pixelSize: Theme.size.body
                    font.features: { "tnum": 1 }
                    color: slot.c.text
                }
            }
            Text {
                anchors.right: parent.right
                textFormat: Text.PlainText
                text: slot.modelData.networkName || ""
                font.family: slot.c.font; font.pixelSize: Theme.size.caption
                color: slot.c.faint
            }
        }
    }
}
