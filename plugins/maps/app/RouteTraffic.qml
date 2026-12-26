import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M
import "TrafficInfo.js" as Info

// Under a route's ways in the sidebar: the disturbances of the traffic on the one picked (Traffic), those that matter most first. A click opens
// one on the map; of many the first ones show, and the last row brings the rest. Nothing on the way says nothing.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject traffic
    property int at: -1                 // the row the keys are on
    property bool active: false
    signal shown(int index)
    spacing: 2

    Repeater {
        model: root.traffic.shown
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: root.traffic.kindOf(modelData).glyph
            glyphColor: root.traffic.tint(modelData, root.c)
            glyphMiddle: name.y + name.height / 2
            implicitHeight: 48
            selected: root.at === index
            active: root.active
            onClicked: root.shown(index)
            component Line: Text { elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font; font.features: { "tnum": 1 } }
            Line {
                id: far
                anchors { right: parent.right; rightMargin: 10 }
                y: 8
                text: M.distance(row.modelData.metres, Prefs.imperial)
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
            Line {
                id: name
                x: 40; y: 6
                width: far.x - 48
                text: root.traffic.kindOf(row.modelData).label
                color: row.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            }
            Line {
                x: 40; y: 26
                width: parent.width - 50
                text: [Info.brief(row.modelData, root.traffic.now, root.traffic.form), row.modelData.title].filter(t => t).join(" · ")
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
        }
    }
    AppNavRow {
        visible: root.traffic.more > 0
        c: root.c
        glyph: "chevron-down"; quiet: true
        label: root.traffic.more + " more on the route"
        selected: root.at === root.traffic.shown.length
        active: root.active
        onClicked: { root.shown(root.traffic.shown.length); root.traffic.unfold() }
    }
    Text {
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 4
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.traffic.words
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
}
