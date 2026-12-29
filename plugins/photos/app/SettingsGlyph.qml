import QtQuick
import qs

// The glyph beside a title in Settings. What is drawn of it begins level with the title's capitals: each glyph has its own empty room
// over it, so the boxes level leave some lower than others (Jari, #6259)
Text {
    required property QtObject c
    required property Text beside           // the title
    property real begins: 0                 // where that begins, in what holds the glyph
    property string glyph
    property string tone: ""                // "warn" or "bad"
    property color calm: c.dim              // with neither
    TextMetrics { id: ink; font: root.font; text: root.text }
    TextMetrics { id: capital; font: root.beside.font; text: "H" }
    id: root
    y: Math.round(begins + beside.baselineOffset + capital.tightBoundingRect.y - baselineOffset - ink.tightBoundingRect.y)
    textFormat: Text.PlainText
    text: Icons.g(glyph); font.family: Icons.familyLight; font.pixelSize: 19
    color: tone === "bad" ? c.danger : tone === "warn" ? Theme.caution : calm
}
