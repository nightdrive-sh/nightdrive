import QtQuick
import Quickshell.Widgets
import qs
import qs.kit
import "kit/FilePath.js" as FilePath

// A cover with round corners; the podcast glyph until it comes, or when there is none
ClippingRectangle {
    id: root
    required property QtObject c
    required property var covers
    property string url
    property int size: 48
    implicitWidth: size; implicitHeight: size
    radius: Math.max(4, Math.min(12, size / 8))
    color: c.raised
    onUrlChanged: covers.want(url)
    Component.onCompleted: covers.want(url)
    Text {
        visible: picture.status !== Image.Ready
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: Icons.g("podcast"); font.family: Icons.familyLight; font.pixelSize: root.width * 0.42
        color: root.c.faint
    }
    Image {
        id: picture
        readonly property string file: root.covers.file(root.url, root.covers.count)
        anchors.fill: parent
        source: file ? FilePath.url(file) : ""
        // Twice the size it shows at, for a dense screen; by its first size, as a new one reads the file again
        sourceSize: Qt.size(root.size * 2, root.size * 2)
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        mipmap: true
    }
}
