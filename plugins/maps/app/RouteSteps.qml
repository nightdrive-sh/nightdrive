import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// The picked way's steps, in the sidebar under RoutePane: what to do and how far it is to the next. A click shows its place on
// the map.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property bool active: false
    readonly property bool imperial: ["us", "uk"].includes(Regional.key)
    signal shown(int step)
    spacing: 2

    AppNavSection { c: root.c; text: "Steps"; visible: !!root.route.way }
    Repeater {
        model: root.route.way ? root.route.way.steps : []
        delegate: AppNavRow {
            id: row
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph
            implicitHeight: words.height + 16
            selected: root.route.step === index
            active: root.active
            onClicked: root.shown(index)
            Column {
                id: words
                anchors { left: parent.left; leftMargin: 40; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: row.modelData.text.replace(/\.$/, "")
                    color: row.selected ? root.c.title : root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
                }
                Text {
                    visible: row.modelData.metres > 0
                    textFormat: Text.PlainText
                    text: M.distance(row.modelData.metres, root.imperial)
                    color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                }
            }
        }
    }
}
