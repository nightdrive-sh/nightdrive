import QtQuick
import qs

// A line of words in Settings, under a row or between them
Text {
    required property QtObject c
    width: parent ? parent.width : 0
    wrapMode: Text.Wrap
    textFormat: Text.PlainText
    font.family: c.font; font.pixelSize: Theme.size.small; color: c.dim
}
