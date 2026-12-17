import QtQuick
import qs
import qs.kit

// A row of Chat's sidebar: a channel (#) or a person, its name, and how much waits there. Unread lines make the name
// brighter with their count beside it, quiet; a line naming the user (or any line in a conversation with one person)
// is a filled badge in the theme's colour, so the two are told apart at a glance. The network's name shows small only
// when it tells two rows apart (two #linux). A person here has a green dot on the glyph.
AppNavRow {
    id: row
    property string name
    property string network: ""         // shown small after the name, "" when it isn't needed
    property int unread: 0
    property int mentions: 0
    property bool person: false
    property bool here: false
    glyph: person ? "user" : "hash"
    label: ""
    glyphColor: selected ? c.accent : person && !here ? c.faint : c.dim

    Rectangle {
        visible: row.person && row.here
        width: 7; height: 7; radius: 3.5
        color: row.c.ok
        border.color: row.selected ? row.c.sel : row.c.raised; border.width: 1.5
        x: row.glyphItem.x + row.glyphItem.width - 5; y: row.glyphItem.y + row.glyphItem.height - 7
    }
    Row {
        anchors.left: row.glyphItem.right; anchors.leftMargin: 12
        anchors.right: badge.left; anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        spacing: 6
        Text {
            id: nameText
            width: Math.min(implicitWidth, parent.width - (net.visible ? net.width + 6 : 0))
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: row.name
            font.family: row.c.font; font.pixelSize: Theme.size.text
            font.weight: row.selected ? Theme.weight.demibold : row.unread > 0 ? Theme.weight.medium : Theme.weight.normal
            color: row.selected || row.unread > 0 ? row.c.title : row.c.text
        }
        Text {
            id: net
            visible: row.network !== ""
            anchors.baseline: nameText.baseline
            textFormat: Text.PlainText
            text: row.network
            font.family: row.c.font; font.pixelSize: Theme.size.caption
            color: row.c.faint
        }
    }
    Rectangle {
        id: badge
        anchors.right: parent.right; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        readonly property bool loud: row.mentions > 0
        visible: row.unread > 0
        width: visible ? Math.max(20, count.implicitWidth + 12) : 0
        height: 18; radius: 9
        color: loud ? row.c.primary : "transparent"
        Text {
            id: count
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: badge.loud ? String(row.mentions) : String(row.unread)
            font.family: row.c.font; font.pixelSize: Theme.size.caption
            font.weight: badge.loud ? Theme.weight.bold : Theme.weight.normal
            font.features: { "tnum": 1 }
            color: badge.loud ? row.c.solid : row.c.faint
        }
    }
}
