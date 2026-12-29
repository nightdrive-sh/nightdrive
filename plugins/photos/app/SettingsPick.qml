import QtQuick
import qs

// One of several under each other, of which one is picked: a ring, what it is, a line about it, and at the right what it needs to know
// (put inside; seen while it is picked)
Rectangle {
    id: root
    required property QtObject c
    property string title
    property string note
    property bool picked: false
    default property alias end: ends.data
    readonly property bool stacked: ends.visible && ends.width > 100 && width - words.x - ends.width - 28 < 190
    signal clicked()
    width: parent ? parent.width : 0
    height: 18 + (stacked ? words.height + 8 + ends.height : Math.max(words.height, ends.visible ? ends.height : 0))
    radius: c.radius
    color: picked ? c.sel : hover.hovered && !c.pointerAway ? c.hover : "transparent"
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    // Its top level with the title's capitals, as a row's glyph
    Rectangle {
        TextMetrics { id: capital; font: name.font; text: "H" }
        x: 11; y: Math.round(words.y + name.baselineOffset + capital.tightBoundingRect.y)
        width: 16; height: 16; radius: 8
        color: root.picked ? root.c.title : "transparent"
        border.width: root.picked ? 5 : 1
        border.color: root.picked ? root.c.primary : root.c.faint
    }
    Column {
        id: words
        x: 41; y: root.stacked ? 9 : (parent.height - height) / 2
        width: parent.width - x - 14 - (ends.visible && !root.stacked ? ends.width + 14 : 0)
        spacing: 2
        Text { id: name; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: root.title; font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium; color: root.c.text }
        SettingsText { c: root.c; text: root.note }
    }
    Row {
        id: ends
        visible: root.picked && children.length > 0
        x: root.stacked ? words.x : parent.width - width - 12
        y: root.stacked ? words.y + words.height + 8 : (parent.height - height) / 2
    }
}
