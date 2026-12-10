import QtQuick
import qs
import qs.kit

// What went wrong, at the foot of the page: the app's backend's message, a line it means to be read (Garage: "Another
// VM has the ssh port"), in the danger colour, until ✕ (dismissed) or the app clears text, e.g. on its next call. Two
// lines at most, so it never covers the page: the whole of a longer one belongs in the app's log.
// tone gives it another colour and glyph for a word that isn't a failure (Files' print panel: the printer doesn't
// answer, #4927, in Theme.caution with "circle-alert"); closable false leaves out ✕, for a line the app clears itself.
Rectangle {
    id: root
    required property QtObject c
    property string text: ""
    property color tone: c.danger
    property string glyph: "triangle-alert"
    property bool closable: true
    signal dismissed()
    visible: text !== ""
    implicitHeight: Math.max(36, line.implicitHeight + 16)
    radius: 8
    color: Qt.rgba(tone.r, tone.g, tone.b, 0.12)
    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.4)

    Text {
        id: mark
        textFormat: Text.PlainText
        x: 12; anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(root.glyph); font.family: Icons.family; font.pixelSize: 13
        color: root.tone
    }
    Text {
        id: line
        textFormat: Text.PlainText
        anchors.left: mark.right; anchors.leftMargin: 10
        anchors.right: root.closable ? close.left : parent.right; anchors.rightMargin: root.closable ? 8 : 12
        anchors.verticalCenter: parent.verticalCenter
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        text: root.text
        color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    AppIconButton {
        id: close
        visible: root.closable
        anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
        c: root.c; glyph: "x"; glyphSize: 12; tip: "Dismiss"; tipSide: "above"
        onClicked: root.dismissed()
    }
}
