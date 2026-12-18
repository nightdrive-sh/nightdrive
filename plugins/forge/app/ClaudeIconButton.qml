import QtQuick
import qs
import qs.kit

// Claude's button among a page header's bare glyphs (Rename, Trash, Full screen; #5433): a glyph as its neighbours, not
// the kit's ClaudeButton, whose 36 px pill with a ground sat lower than the 26 px glyphs in the header's row (a Row lines
// its children up at the top) and stood out among them, as Files found too (#5168). While Claude asks it is the kit's
// pill all the same, lit and in words, centred on the row, as that is worth standing out. The library's header keeps
// ClaudeButton: its neighbours are pills of the same size.
Item {
    id: root
    required property QtObject c
    property bool asks: false
    property string tip: "Ask Claude"
    signal clicked()
    implicitWidth: asks ? pill.implicitWidth : glyph.implicitWidth
    implicitHeight: glyph.implicitHeight      // the row's height stays the glyphs' while the pill shows
    AppIconButton {
        id: glyph
        visible: !root.asks
        c: root.c; glyph: "bot"; glyphSize: 20   // its neighbours are 18 (#5466); the robot is drawn smaller in its box than they
        tip: root.tip; keys: "⌘J"; tipAlign: "right"
        onClicked: root.clicked()
    }
    ClaudeButton {
        id: pill
        visible: root.asks
        anchors.verticalCenter: parent.verticalCenter
        c: root.c; asks: true; tip: root.tip
        onClicked: root.clicked()
    }
}
