import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// The sidebar's top while a route is open: where from, where to, how, and the ways found. Under it come its steps
// (RouteSteps), or Favourites and Recents while an end is picked (MapsSidebar).
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject route
    property int index: -1              // the row of the sidebar's the keys are on
    property bool active: false
    signal shown(int index)
    spacing: 2

    component End: Rectangle {
        id: end
        property string which
        property string word
        readonly property var place: root.route[which]
        readonly property bool picked: root.route.picking === which
        Layout.fillWidth: true
        implicitHeight: 34
        radius: 8
        color: picked ? root.c.sel : over.hovered ? root.c.hover : "transparent"
        border.color: picked ? root.c.primary : root.c.line
        Text {
            id: label
            x: 12; anchors.verticalCenter: parent.verticalCenter
            width: 36
            textFormat: Text.PlainText
            text: end.word
            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Text {
            anchors { left: label.right; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: end.place ? end.place.name : end.picked ? "Search or click the map" : "Choose a place"
            color: end.place ? root.c.text : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.route.choose(end.which) }
    }

    RowLayout {
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset
        spacing: 4
        ColumnLayout {
            spacing: 6
            End { which: "from"; word: "From" }
            End { which: "to"; word: "To" }
        }
        ColumnLayout {
            spacing: 14
            Layout.preferredWidth: 26
            AppIconButton { c: root.c; glyph: "x"; tip: "Close route"; keys: "Esc"; tipAlign: "right"; onClicked: root.route.close() }
            AppIconButton { c: root.c; glyph: "arrow-up-down"; tip: "Reverse route"; keys: "b"; tipAlign: "right"; onClicked: root.route.swap() }
        }
    }
    AppSegments {
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset; Layout.rightMargin: root.c.inset; Layout.topMargin: 10; Layout.bottomMargin: 6
        c: root.c; glyphs: true; fills: true
        options: [{ label: "Car", glyph: "car", tip: "By car", keys: "m" }, { label: "Bike", glyph: "bike", tip: "By bike", keys: "m" },
                  { label: "On foot", glyph: "footprints", tip: "On foot", keys: "m" }]
        current: root.route.modes.indexOf(root.route.mode)
        onPicked: i => root.route.go(root.route.modes[i])
    }
    Text {
        readonly property string said: root.route.picking ? "" : root.route.trouble || (root.route.busy ? "Finding a route…" : "")
        visible: said !== ""
        Layout.fillWidth: true
        Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset; Layout.topMargin: 8
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: said
        color: root.route.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
    }

    // The ways: the first is Valhalla's best, by more than its time (turns, quiet streets)
    Repeater {
        model: root.route.picking ? [] : root.route.routes
        delegate: AppNavRow {
            id: way
            required property var modelData
            required property int index
            readonly property bool taken: root.route.index === index
            c: root.c
            glyph: ({ car: "car", bike: "bike", foot: "footprints" })[root.route.mode]
            glyphColor: taken ? root.c.accent : root.c.dim
            implicitHeight: 50
            selected: root.index === index
            active: root.active
            onClicked: root.shown(index)
            Column {
                anchors { left: parent.left; leftMargin: 40; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                component Line: Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font }
                Line {
                    text: M.duration(way.modelData.seconds) + "  ·  " + M.distance(way.modelData.metres, Prefs.imperial)
                    color: way.taken ? root.c.title : root.c.text; font.pixelSize: Theme.size.text; font.weight: way.taken ? Theme.weight.demibold : Theme.weight.normal
                    font.features: { "tnum": 1 }
                }
                Line {
                    visible: text !== ""
                    text: [way.modelData.via ? "Via " + way.modelData.via : "", way.modelData.toll ? "toll" : "", way.modelData.ferry ? "ferry" : ""].filter(t => t).join(" · ")
                    color: root.c.dim; font.pixelSize: Theme.size.small
                }
            }
        }
    }
}
