import QtQuick
import QtQuick.Layouts
import qs

// A heading among a sidebar's rows (AppNavRow): small capitals, faint, with room over it, and a button at its right when
// it has one to add a row there (Tasks' Projects +, Notes' Folders). Tasks' (#3885).
Text {
    id: root
    required property QtObject c
    property string glyph: ""           // the button's, e.g. "plus"; none without
    property string tip: ""
    property string keys: ""
    signal clicked()
    Layout.fillWidth: true
    Layout.leftMargin: c.compact ? 8 : 14      // AppNavRow's sides
    Layout.rightMargin: c.compact ? 8 : 14
    Layout.preferredHeight: c.compact ? 37 : 40     // a Text's implicitHeight is its own
    leftPadding: 14
    bottomPadding: 8
    verticalAlignment: Text.AlignBottom
    textFormat: Text.PlainText
    elide: Text.ElideRight
    font.family: c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
    font.capitalization: Font.AllUppercase
    color: c.faint
    AppIconButton {
        visible: root.glyph !== ""
        anchors.right: parent.right; anchors.rightMargin: 4
        anchors.bottom: parent.bottom; anchors.bottomMargin: 2
        c: root.c; glyph: root.glyph; glyphSize: 14
        tip: root.tip; keys: root.keys; tipAlign: "right"
        onClicked: root.clicked()
    }
}
