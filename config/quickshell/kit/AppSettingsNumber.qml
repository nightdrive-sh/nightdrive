import QtQuick
import qs

// A large number on a page's top: of what, how much, and a line about it. A click opens the page it is from
Rectangle {
    id: root
    required property QtObject c
    property var tile                       // { glyph, name, number, unit, note, tone (AppSettingsGlyph's) }
    property bool current: false            // the keys are on it
    readonly property bool small: width < 130
    readonly property color tint: tile.tone === "bad" ? c.danger : tile.tone === "warn" ? Theme.caution : c.dim
    signal clicked()
    implicitHeight: words.height + 28
    radius: c.radius
    color: current ? c.sel : hover.hovered && !c.pointerAway ? c.hover : Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.5)
    border.color: c.rowFramed(current, current) ? c.frame : c.line
    border.width: c.rowFramed(current, current) ? 2 : 1
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Column {
        id: words
        x: root.small ? 10 : 16; y: 14; width: parent.width - 2 * x
        spacing: 4
        Row {
            width: parent.width
            spacing: 8
            Text { id: glyph; visible: !root.small; textFormat: Text.PlainText; text: Icons.g(root.tile.glyph); font.family: Icons.familyLight; font.pixelSize: 15; color: root.tint }
            Text { width: parent.width - (glyph.visible ? glyph.width + parent.spacing : 0); elide: Text.ElideRight; textFormat: Text.PlainText; text: root.tile.name; font.family: root.c.font; font.pixelSize: root.small ? Theme.size.caption : Theme.size.small; color: root.c.dim }
        }
        Row {
            spacing: 5
            Text { id: number; textFormat: Text.PlainText; text: root.tile.number; font.family: root.c.font; font.pixelSize: root.small ? Theme.size.display : Theme.size.title; font.weight: Theme.weight.demibold; font.features: { "tnum": 1 }; color: root.c.title }
            Text { anchors.baseline: number.baseline; visible: text !== ""; textFormat: Text.PlainText; text: root.tile.unit; font.family: root.c.font; font.pixelSize: root.small ? Theme.size.caption : Theme.size.text; color: root.c.dim }
        }
        Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: root.tile.note; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.tile.tone ? root.tint : root.c.dim }
    }
}
