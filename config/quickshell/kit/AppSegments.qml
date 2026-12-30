import QtQuick
import qs

// One of a few that go together, as one framed button cut into parts (a segmented switch: Week | Month): the picked
// part filled as AppButton's strong one, and the fill slides to the part clicked, so the switch reads as one thing
// with one state rather than buttons side by side. Each option is { label, glyph, tip, keys }; compact shows the glyphs
// alone (a narrow window), and the tip says the rest. picked(i) on a click: the view sets current itself.
// glyphs shows the glyph beside the word, and fills shares the width it is given equally among the parts (a sidebar's
// switch, Maps' Car | Bike | Walk); where the two don't fit a part together, the glyphs give way, in every part (#6007).
// Part of the apps' kit (README.md).
Rectangle {
    id: root
    required property QtObject c
    property var options: []            // [{ label, glyph, tip, keys }]
    property int current: 0
    property bool compact: false
    property bool glyphs: false          // the glyph beside the word too
    property bool fills: false           // as wide as it is given, its parts equal; its own width is what they want
    property bool large: false           // a page's size, as AppButton's large: 36 high, 14 px words (Calendar, #3977)
    property string tipAlign: "left"     // the tip's edge that lines up with its part's: "left" or "right"
    signal picked(int i)
    // The part at x, the nearest beyond the ends: what is dragged over the switch (Tasks' PageDrop, #6349)
    function partAt(x) {
        for (let i = 0; i < parts.count - 1; i++) { const p = repeater.itemAt(i); if (p && x < parts.x + p.x + p.width) return i }
        return Math.max(0, parts.count - 1)
    }

    // The widest part's glyph and word, from the texts' own widths: what is shown and how wide the parts are follow from
    // them, never the other way, so the measure doesn't loop back
    readonly property real widest: {
        let w = 0
        for (let i = 0; i < parts.count; i++) { const p = repeater.itemAt(i); if (p) w = Math.max(w, p.both) }
        return w
    }
    readonly property bool beside: glyphs && !compact && (!fills || widest + 12 <= Math.floor((width - 2) / Math.max(1, parts.count)))

    implicitWidth: fills ? parts.count * Math.ceil(widest + (large ? 30 : 24)) + 2 : parts.implicitWidth + 2; implicitHeight: large ? 36 : 28; radius: large ? height / 2 : 7     // large: a pill, its picked part too, as Tasks' pill buttons (#3977)
    color: "transparent"
    border.color: c.line
    // Under the pointer it rises over its neighbours, which would otherwise draw over its part's tip
    property int hoveredParts: 0
    z: hoveredParts > 0 ? 1 : 0

    // The fill under the picked part, sliding between them
    Rectangle {
        // parts.count: read again once the Repeater has made its parts (itemAt is null before)
        readonly property Item at: parts.count, repeater.itemAt(root.current)
        visible: at !== null
        x: at ? parts.x + at.x : 0; y: 0
        width: at ? at.width : 0; height: root.height
        radius: root.radius
        color: root.c.sel
        border.color: root.c.primary
        Behavior on x { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
    }

    Row {
        id: parts
        x: 1; height: parent.height
        readonly property int count: repeater.count
        Repeater {
            id: repeater
            model: root.options
            delegate: Item {
                id: part
                required property var modelData
                required property int index
                readonly property bool picked: index === root.current
                readonly property bool marked: (modelData.glyph || "") !== ""
                // Its glyph and word side by side, shown or not
                readonly property real both: (marked && (root.glyphs || root.compact) ? mark.implicitWidth : 0) + (root.compact && marked ? 0 : word.implicitWidth)
                                             + (marked && root.glyphs && !root.compact ? row.spacing : 0)
                // Whole pixels, the odd ones shared out, so the parts end where the frame does
                function edge(i) { return Math.round(i * (root.width - 2) / Math.max(1, parts.count)) }
                width: root.fills ? edge(index + 1) - edge(index) : row.implicitWidth + (!root.large ? 24 : root.compact ? 22 : 30); height: parts.height
                z: hover.hovered ? 1 : 0
                onZChanged: root.hoveredParts += hover.hovered ? 1 : -1
                // a part taken away while hovered (the model changed) counts down too, or the row stayed raised (#4775)
                Component.onDestruction: if (z > 0) root.hoveredParts = Math.max(0, root.hoveredParts - 1)
                // Under the pointer, the part not picked lights as a button does; the picked one has its fill
                Rectangle {
                    anchors.fill: parent; anchors.margins: 1
                    radius: root.radius - 1
                    visible: hover.hovered && !part.picked
                    color: root.c.hover
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.picked(part.index) }
                Row {
                    id: row
                    anchors.centerIn: parent
                    spacing: 8
                    Text {
                        id: mark
                        textFormat: Text.PlainText
                        visible: (root.compact || root.beside) && part.marked
                        anchors.verticalCenter: parent.verticalCenter
                        text: Icons.g(part.modelData.glyph || ""); font.family: Icons.family; font.pixelSize: !root.large ? 13 : root.compact ? 18 : 15      // alone in a large one as AppHeaderButton's (#5682), beside a word as AppButton's
                        color: part.picked ? root.c.accent : root.c.dim
                    }
                    Text {
                        id: word
                        textFormat: Text.PlainText
                        visible: !root.compact || !part.marked
                        anchors.verticalCenter: parent.verticalCenter
                        text: part.modelData.label || ""; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.text : Theme.size.small
                        color: part.picked || hover.hovered ? root.c.title : root.c.text
                    }
                }
                Tip {
                    x: root.tipAlign === "left" ? 0 : parent.width - width; y: parent.height + 8
                    c: root.c; text: part.modelData.tip || ""; keys: part.modelData.keys || ""; hovered: hover.hovered
                }
            }
        }
    }
}
