import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "MapMath.js" as M

// What is otherwise on an open route than when it was saved, a line each (RouteKeep.news): a charger that is out of order, a way that takes
// longer. A click shows the stop, or opens the row that tells more.
ColumnLayout {
    id: root
    required property QtObject c
    required property QtObject keep     // RouteKeep
    spacing: 0
    Repeater {
        model: root.keep.news
        delegate: Item {
            id: line
            required property var modelData
            readonly property bool leads: modelData.stop >= 0 || modelData.fold !== ""
            Layout.fillWidth: true
            Layout.leftMargin: root.c.inset + 12; Layout.rightMargin: root.c.inset
            implicitHeight: words.height + 10
            Text {
                id: icon
                y: 5
                textFormat: Text.PlainText
                text: Icons.g(line.modelData.glyph); font.family: Icons.familyLight; font.pixelSize: 15
                color: root.c.warning
            }
            Text {
                id: words
                anchors { left: icon.right; leftMargin: 10; right: parent.right }
                y: 5
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: line.modelData.text || "The way takes " + M.duration(Math.abs(line.modelData.more)) + (line.modelData.more > 0 ? " more" : " less") + " than when saved"
                color: line.leads && over.hovered ? root.c.title : root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            HoverHandler { id: over; enabled: line.leads; cursorShape: Qt.PointingHandCursor }
            TapHandler {
                enabled: line.leads
                onTapped: { const n = line.modelData, h = root.keep.hands; if (n.stop >= 0) h.charge.show(h.chargers.spot(h.route.places[n.stop])); else h.rows.toCharging() }
            }
        }
    }
}
