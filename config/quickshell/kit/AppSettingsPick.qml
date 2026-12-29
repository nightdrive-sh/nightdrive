import QtQuick
import qs
import "SettingsFrame.js" as Frame

// One of several under each other, of which one is picked: a ring, what it is, a line about it, and at the right what it needs to know
// (put inside; seen while it is picked). ↑ ↓ stop at each (AppSettings), and ⏎ picks it
Rectangle {
    id: root
    required property QtObject c
    property string title
    property string note
    property bool picked: false
    default property alias end: ends.data
    readonly property bool stacked: ends.visible && ends.width > 100 && width - words.x - ends.width - 28 < 190
    signal clicked()
    property bool current: false            // AppSettings', as AppSettingsStop's
    property var frame: null
    readonly property bool here: current && !!frame && !frame.aside
    readonly property bool settingsStop: visible
    onSettingsStopChanged: { taken(); const f = Frame.of(parent); if (f) Qt.callLater(f.settle) }
    // Picked by a click or a key of the app's own, or come to sight as the picked one: the keys go on from it
    onPickedChanged: taken()
    function taken() { const f = picked && visible ? Frame.of(parent) : null; if (f) f.pick(root) }
    function act() {
        const field = picked ? Array.from(ends.children).find(it => it.input) : null
        if (field) { field.input.forceActiveFocus(); field.input.selectAll() } else if (!picked) clicked()
    }
    function turn() { return false }
    width: parent ? parent.width : 0
    height: 18 + (stacked ? words.height + 8 + ends.height : Math.max(words.height, ends.visible ? ends.height : 0))
    radius: c.radius
    color: picked ? c.sel : current || hover.hovered && !c.pointerAway ? c.hover : "transparent"
    border.color: c.rowLine(false, here, false, here, true)
    border.width: c.rowFramed(here, here) ? 2 : 1
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: { const f = Frame.of(root); if (f) { f.pick(root); f.aside = false } root.clicked() } }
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
        AppSettingsText { c: root.c; text: root.note }
    }
    Row {
        id: ends
        visible: root.picked && children.length > 0
        x: root.stacked ? words.x : parent.width - width - 12
        y: root.stacked ? words.y + words.height + 8 : (parent.height - height) / 2
    }
}
