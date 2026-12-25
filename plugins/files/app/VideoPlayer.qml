import QtQuick
import qs
import qs.kit
import "Video.js" as Video

// A video's player in the previews (#3430): its frame (peek.py's `poster`) until it plays, the video over it
// (VideoSurface, Qt Multimedia, loaded here as the first one plays and only where Video.js found it: the caller checks
// Video.supported first and otherwise shows the frame as before), and the controls under it (PlayerBar, as a sound's). A click on the picture
// plays or pauses it. As AudioPlayer: the caller binds `path` to the file while it is shown and to "" when it isn't, so
// another file, the big preview closing or the pane hiding stops it; `autoplay` starts each new path at once (the big
// preview), the pane waits for a click. `fill`: the picture takes the height it is given (the big preview); without it
// the player is as tall as the frame at its width, up to maxHeight (the pane).
Item {
    id: root
    required property QtObject c
    property string path: ""
    property string poster: ""                // the frame's URL
    property real duration: 0                 // seconds, from peek.py's ffprobe
    property bool autoplay: false
    property bool big: false
    property bool fill: false
    property real maxHeight: 400
    property string error: ""
    // Set as the first video is asked to play or seek, and kept. Making the surface loads Qt Multimedia's FFmpeg and all
    // its libraries, and the window stands still for it (~0.5 s): not at Files' start, where it was half of the time
    // (#5942), nor as a video is only picked in the list
    property bool wanted: false
    property var todo: null                   // [function, argument] of the surface, asked before there was one
    readonly property var surface: loader.item
    readonly property bool playing: !!surface && surface.playing
    readonly property real length: duration > 0 ? duration : surface ? surface.length : 0
    // The frame's shape (16:9 until it is read), for the pane's height
    readonly property real aspect: frame.implicitWidth > 0 ? frame.implicitHeight / frame.implicitWidth : 9 / 16
    implicitWidth: 320
    implicitHeight: (fill ? 240 : Math.min(maxHeight, width * aspect)) + gap + bar.implicitHeight + (error ? errorText.implicitHeight : 0)
    readonly property real gap: big ? 10 : 6

    function play() { ask("play") }
    function toggle() { ask("toggle") }
    function skip(d) { ask("skip", d) }
    function seek(t) { ask("seek", t) }
    function ask(what, arg) {
        if (!path) return
        if (surface) surface[what](arg)
        else { todo = [what, arg]; wanted = true }
    }
    function doAsked() {
        const t = todo
        todo = null
        if (t && path && surface) surface[t[0]](t[1])
    }

    // Later, so the surface has taken the new path (and stopped the old one) first
    onPathChanged: { error = ""; todo = null; if (autoplay && path) Qt.callLater(() => { if (root.path && !root.playing) root.play() }) }

    Item {
        id: screen
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.bottom: bar.top; anchors.bottomMargin: root.gap
        clip: true
        Image {
            id: frame
            anchors.fill: parent
            visible: !(root.surface && root.surface.started)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            cache: false
            source: root.poster
        }
        Loader {
            id: loader
            anchors.fill: parent
            // Never without the module: the caller shows the frame instead, but this player is made all the same
            active: root.wanted && Video.supported(root)
            source: "VideoSurface.qml"
            onLoaded: Qt.callLater(root.doAsked)    // later: the Binding below gives it its path first
        }
        Binding { target: loader.item; property: "path"; value: root.path; when: loader.status === Loader.Ready }
        Connections {
            target: loader.item
            function onFailed(text) { root.error = "Can't play: " + text }
        }
        MouseArea {
            anchors.fill: parent
            enabled: root.path !== ""
            cursorShape: Qt.PointingHandCursor
            onClicked: root.toggle()
        }
        // Paused or not started, a play glyph over the middle says the picture plays
        Rectangle {
            visible: root.path !== "" && !root.playing && root.error === ""
            anchors.centerIn: parent
            width: root.big ? 64 : 40; height: width; radius: width / 2
            color: Qt.rgba(0, 0, 0, 0.5)
            Text {
                anchors.centerIn: parent
                anchors.horizontalCenterOffset: 2       // the triangle's weight sits left of its box
                text: Icons.g("play")
                font.family: Icons.family; font.pixelSize: root.big ? 28 : 18
                color: "white"
            }
        }
    }
    PlayerBar {
        id: bar
        anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: errorText.visible ? errorText.top : parent.bottom
        c: root.c
        big: root.big
        playing: root.playing
        position: root.surface ? root.surface.position : 0
        duration: root.length
        ready: root.path !== ""
        onToggled: root.toggle()
        onSeeked: t => root.seek(t)
    }
    Text {
        id: errorText
        visible: root.error !== ""
        anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.error
        color: Theme.danger
        font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
}
