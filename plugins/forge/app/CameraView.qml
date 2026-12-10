import QtQuick
import qs

// What the printer's camera sees, or until it has seen something (or without a camera) the print's picture, with whether
// it is live in the corner. Always whole: the bed's edges are what is looked at.
Rectangle {
    id: view
    required property QtObject c
    property var camera: null                   // Camera.qml; null: only the picture
    property string picture: ""                 // a file
    readonly property bool seen: camera !== null && camera.source !== ""
    readonly property bool photo: seen || /\/thumb\.jpg$/.test(picture)    // a camera's: the finished print on the bed
    // The height its width asks for: the camera's own shape, so no bars beside its picture
    readonly property real ratio: photo && image.implicitWidth > 0 ? image.implicitHeight / image.implicitWidth : 0.5625
    radius: c.radius                            // the kit's card corners (AppLook)
    color: photo ? "black" : c.raised
    clip: true

    Image {
        id: image
        anchors.fill: parent
        anchors.margins: view.photo ? 0 : 16
        source: view.seen ? view.camera.source : view.picture ? "file://" + view.picture.split("/").map(encodeURIComponent).join("/") : ""
        sourceSize: Qt.size(1280, 1280)
        retainWhileLoading: true                // the last one stays until the next is read, without a flash between
        cache: false
        fillMode: Image.PreserveAspectFit; asynchronous: true; mipmap: true
    }
    Text {
        visible: !view.seen && !view.picture
        anchors.centerIn: parent
        text: Icons.g("box"); font.family: Icons.familyLight; font.pixelSize: 40; color: view.c.faint
    }
    Rectangle {
        visible: view.seen
        x: 10; anchors.bottom: parent.bottom; anchors.bottomMargin: 10
        width: mark.width + 16; height: 24; radius: height / 2     // a pill, as the kit's caps and buttons
        color: Qt.rgba(0, 0, 0, 0.6)
        Row {
            id: mark
            anchors.centerIn: parent
            spacing: 6
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: view.camera && view.camera.live ? view.c.ok : view.c.dim }
            // White on its own dark ground whatever the theme: it lies on a photograph
            Text { text: view.camera && view.camera.live ? "live" : view.camera ? view.camera.age : ""; font.family: view.c.font; font.pixelSize: Theme.size.small; color: "white" }
        }
    }
}
