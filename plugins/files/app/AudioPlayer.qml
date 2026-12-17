import QtQuick
import qs
import qs.kit

// A sound file's player in the previews (#3416): the controls (PlayerBar: Play / Pause, the time played, a bar to seek,
// the length) over the kit's AppAudio (ffmpeg into PipeWire, "Files" in the Sound menu). The caller
// binds `path` to the file while it is shown and to "" when it isn't: AppAudio stops on a new path, so another file,
// the big preview closing or the pane hiding never leaves the old one playing. `autoplay` starts each new path at once
// (the big preview, as Quick Look does); the pane waits for a click. `big` is the big preview's larger size.
Item {
    id: root
    required property QtObject c
    property string path: ""
    property real duration: 0                 // seconds, from peek.py's ffprobe
    property string title: ""
    property bool autoplay: false
    property bool big: false
    readonly property bool playing: audio.playing
    property string error: ""
    implicitHeight: big ? 64 : 44
    implicitWidth: 320

    function toggle() { if (path) audio.toggle() }
    function skip(d) { if (path) audio.skip(d) }

    // Later, so AppAudio has taken the new path (and stopped the old one) and the length is set before it starts
    onPathChanged: { error = ""; if (autoplay && path) Qt.callLater(() => { if (root.path && !audio.playing) audio.play() }) }

    AppAudio {
        id: audio
        app: "Files"
        path: root.path
        title: root.title
        duration: root.duration
        onFailed: text => root.error = text
    }

    PlayerBar {
        anchors.fill: parent
        c: root.c
        big: root.big
        playing: audio.playing
        position: audio.position
        duration: root.duration
        ready: root.path !== ""
        onToggled: root.toggle()
        onSeeked: t => audio.seek(t)          // paused, it moves the place and stays paused
    }
    Text {
        visible: root.error !== ""
        anchors.top: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.error
        color: Theme.danger
        font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
}
