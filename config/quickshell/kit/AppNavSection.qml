import QtQuick
import QtQuick.Layouts
import qs

// A heading among a sidebar's rows (AppNavRow): small capitals, faint, with room over it, and a button at its right when
// it has one to add a row there (Tasks' Projects +, Notes' Folders). Tasks' (#3885).
// One that folds the rows under it (folds: Tasks' More, #4135) is a button itself: a step brighter than a plain
// heading, brighter still under the pointer, with a chevron after its name that points down while it is open.
Text {
    id: root
    required property QtObject c
    property string glyph: ""           // the button's, e.g. "plus"; none without
    property string tip: ""
    property string keys: ""
    property bool folds: false          // a click on the heading itself folds or unfolds (toggled)
    property bool open: false
    readonly property bool hovered: hover.hovered && !c.pointerAway
    signal clicked()
    signal toggled()
    Layout.fillWidth: true
    Layout.leftMargin: c.compact ? 8 : 14      // AppNavRow's sides
    Layout.rightMargin: c.compact ? 8 : 14
    Layout.preferredHeight: c.compact ? 37 : 40     // a Text's implicitHeight is its own
    leftPadding: 14
    // The chevron's room after the name, so a long one gives way to it
    rightPadding: folds ? 6 + chevron.width : 0
    bottomPadding: 8
    verticalAlignment: Text.AlignBottom
    textFormat: Text.PlainText
    elide: Text.ElideRight
    font.family: c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold; font.letterSpacing: 1.1
    font.capitalization: Font.AllUppercase
    color: !folds ? c.faint : hovered ? c.text : c.dim
    HoverHandler { id: hover; enabled: root.folds; cursorShape: Qt.PointingHandCursor }
    TapHandler { enabled: root.folds; onTapped: root.toggled() }
    Text {
        id: chevron
        textFormat: Text.PlainText
        visible: root.folds
        x: root.leftPadding + Math.min(root.contentWidth, root.width - root.leftPadding - root.rightPadding) + 6
        // Level with the capitals' middle, which sits a little over the line's (no descenders under it)
        y: root.height - root.bottomPadding - root.contentHeight / 2 - height / 2 - 1
        text: Icons.g(root.open ? "chevron-down" : "chevron-right"); font.family: Icons.familyLight; font.pixelSize: 13
        color: root.color
    }
    AppIconButton {
        visible: root.glyph !== ""
        anchors.right: parent.right; anchors.rightMargin: 4
        anchors.bottom: parent.bottom; anchors.bottomMargin: 2
        c: root.c; glyph: root.glyph; glyphSize: 14
        tip: root.tip; keys: root.keys; tipAlign: "right"
        onClicked: root.clicked()
    }
}
