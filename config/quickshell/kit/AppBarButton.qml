import QtQuick
import qs

// A button of the bar over what a view shows (the actions over Mail's message, over Notes' note): no frame, its glyph
// and name dim until the pointer is on it, a quiet fill then. strong, the one Enter presses, is filled and lit all along.
// compact drops the name, so a narrow bar keeps the glyphs and the tip says the rest. The tip goes below it, from its
// left edge (tipAlign "right" for one at the bar's end, so it stays inside the window). Under the pointer it rises over
// its neighbours, which would otherwise draw over its tip.
Rectangle {
    id: root
    required property QtObject c
    property string glyph: ""
    property int glyphSize: !large ? 14 : labelShown ? 16 : 18     // large and alone: AppHeaderButton's (#5682)
    property string label: ""
    property bool compact: false
    property bool large: false         // a page's size, as AppButton's large: 36 high, 14 px words (Notes, #3977)
    property bool strong: false        // what Enter does (Notes' Edit): a quiet fill and the accent, still no frame
    property string tip: ""
    property string keys: ""
    property string tipAlign: "left"
    readonly property bool labelShown: label !== "" && !compact
    readonly property alias hovered: hover.hovered
    signal clicked()
    implicitWidth: row.implicitWidth + (!large ? 20 : labelShown ? 24 : 18)
    implicitHeight: large ? 36 : 30
    radius: large ? height / 2 : 8     // large: a pill, as Tasks' buttons (#3977)
    z: hovered ? 1 : 0
    color: strong ? (hovered ? c.sel : c.hover) : hovered ? c.hover : "transparent"
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 7
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.glyph); font.family: Icons.family; font.pixelSize: root.glyphSize
            color: root.strong ? root.c.accent : root.hovered ? root.c.title : root.c.text     // AppButton's text colour (#3977)
        }
        Text {
            textFormat: Text.PlainText
            visible: root.labelShown
            anchors.verticalCenter: parent.verticalCenter
            // Medium as AppButton's (Tasks' bar): regular read thinner beside them (#3977)
            text: root.label; font.family: root.c.font; font.pixelSize: root.large ? Theme.size.text : Theme.size.small
            font.weight: Theme.weight.medium
            color: root.strong ? root.c.title : root.hovered ? root.c.title : root.c.text
        }
    }
    Tip { x: root.tipAlign === "right" ? parent.width - width : 0; y: parent.height + 6; c: root.c; text: root.tip; keys: root.keys; hovered: root.hovered }
}
