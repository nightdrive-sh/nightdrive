import QtQuick
import qs

// A button that is only a glyph (Back, Settings, Mark all read): a fill under the pointer, and a tip with its key. Under
// the pointer it rises over its neighbours, which would otherwise draw over its tip. picked is the one picked among several
// (Tasks' Ask row's glyph, #4970): the selection's ground, as AppRow's selected, and the glyph in the text colour.
Rectangle {
    id: root
    required property QtObject c
    property string glyph
    property int glyphSize: 14
    property color glyphColor: c.dim        // at rest; under the pointer it takes the text colour
    property color hoverColor: c.hover
    property string tip: ""
    property string keys: ""
    property string tipSide: "below"       // "below", "above" or "right"
    property string tipAlign: "left"       // below or above: the tip's edge that lines up with the button's ("left", or
                                           // "right" for one at the window's right edge, so a clipping page doesn't cut it)
    // The pointer's target around the glyph, when larger than the button drawn (Tasks: 44, the touch guidelines' size):
    // the fill stays the button's size. 0: the button's own size, as before
    property int hitSize: 0
    property bool picked: false
    property color hoverGlyphColor: c.text  // under the pointer (white on Tasks' red remove ×)
    readonly property alias hovered: hover.hovered
    signal clicked()
    implicitWidth: 26; implicitHeight: 26; radius: 6
    z: hovered ? 1 : 0
    color: picked ? c.sel : hovered ? hoverColor : "transparent"
    Item {
        anchors.centerIn: parent
        width: Math.max(parent.width, root.hitSize); height: Math.max(parent.height, root.hitSize)
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.clicked() }
    }
    Text {
        textFormat: Text.PlainText
        anchors.centerIn: parent
        text: Icons.g(root.glyph); font.family: Icons.family; font.pixelSize: root.glyphSize
        color: root.hovered ? root.hoverGlyphColor : root.picked ? root.c.text : root.glyphColor
    }
    Tip {
        x: root.tipSide === "right" ? parent.width + 8 : root.tipAlign === "right" ? parent.width - width : 0
        y: root.tipSide === "right" ? (parent.height - height) / 2 : root.tipSide === "above" ? -height - 8 : parent.height + 8
        c: root.c; text: root.tip; keys: root.keys; hovered: root.hovered
    }
}
