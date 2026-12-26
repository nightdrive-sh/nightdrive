import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M
import "Stops.js" as Stops

// The picked way's steps, in the sidebar under RoutePane: in parts from each place to the next ("A → B"), what to
// do and how far it is to the one after. A click shows its place on
// the map.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property bool active: false
    signal shown(int step)
    spacing: 2

    Repeater {
        model: root.route.way ? root.route.way.parts : []
        delegate: ColumnLayout {
            id: part
            required property var modelData
            required property int index
            readonly property int end: index + 1 < root.route.way.parts.length ? root.route.way.parts[index + 1].step : root.route.way.steps.length
            Layout.fillWidth: true
            spacing: 2
            AppNavSection {
                id: head
                c: root.c
                text: Stops.letter(part.index) + " → " + Stops.letter(part.index + 1)
                rightPadding: 14 + much.width
                Text {
                    id: much
                    anchors { right: parent.right; rightMargin: 12; bottom: parent.bottom; bottomMargin: head.bottomPadding }
                    textFormat: Text.PlainText
                    text: M.duration(part.modelData.seconds) + "  ·  " + M.distance(part.modelData.metres, Prefs.imperial)
                    color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                }
            }
            Repeater {
                model: root.route.way ? root.route.way.steps.slice(part.modelData.step, part.end) : []
                delegate: AppNavRow {
                    id: row
                    required property var modelData
                    required property int index
                    readonly property int at: part.modelData.step + index
                    c: root.c
                    glyph: modelData.glyph
                    implicitHeight: words.height + 16
                    selected: root.route.spot < 0 && root.route.step === at
                    active: root.active
                    onClicked: root.shown(at)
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
                            text: M.distance(row.modelData.metres, Prefs.imperial)
                            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                        }
                        Text {
                            readonly property var stop: row.at === part.end - 1 && root.route.charge && root.route.charge.there ? root.route.charge.there[part.index + 1] : null
                            visible: !!stop
                            width: parent.width
                            wrapMode: Text.Wrap
                            textFormat: Text.PlainText
                            text: !stop ? "" : stop.seconds ? "Charge to " + stop.to + " %, about " + M.duration(stop.seconds) : "No need to charge here"
                            color: root.c.accent; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                        }
                        Text {
                            visible: root.route.outStep === row.at
                            width: parent.width
                            wrapMode: Text.Wrap
                            textFormat: Text.PlainText
                            text: visible ? "The charge runs out on this stretch, about " + M.distance(Charge.rough(root.route.charge.out), Prefs.imperial) + " from the start" : ""
                            color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.small
                        }
                    }
                }
            }
        }
    }
}
