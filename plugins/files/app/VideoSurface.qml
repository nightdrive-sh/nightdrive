import QtQuick
import QtMultimedia
import "Format.js" as Format

// A video's picture and sound through Qt Multimedia (its FFmpeg backend, sound to PipeWire), for VideoPlayer, which
// loads this only where Video.js found the module: it is the one file of Files that imports it. The file opens only
// once it is asked to play or seek (started), not as it is picked, so going through a folder of videos opens none;
// a new path stops it and forgets it. Its picture shows only once started, the frame peek.py drew in its place before.
Item {
    id: root
    property string path: ""
    property bool started: false
    readonly property bool playing: player.playbackState === MediaPlayer.PlayingState
    readonly property real position: player.position / 1000          // seconds
    readonly property real length: player.duration / 1000            // seconds, once it is open
    property real pending: -1                 // a seek asked before the file was open, done once it is
    signal failed(string text)

    function play() {
        started = true
        // At its end it starts again from the start, as AppAudio does
        if (player.mediaStatus === MediaPlayer.EndOfMedia) player.position = 0
        player.play()
    }
    function pause() { player.pause() }
    function toggle() { if (playing) pause(); else play() }
    function seek(t) {
        const ms = Math.max(0, Math.round(t * 1000))
        if (!started) { started = true; pending = ms; return }  // opens it paused, at that place
        if (player.mediaStatus === MediaPlayer.LoadingMedia) pending = ms
        else player.position = player.duration > 0 ? Math.min(player.duration, ms) : ms
    }
    function skip(d) { seek(position + d) }

    onPathChanged: { player.stop(); started = false; pending = -1 }
    Component.onDestruction: player.stop()

    MediaPlayer {
        id: player
        source: root.started && root.path ? Format.url(root.path) : ""
        videoOutput: out
        audioOutput: AudioOutput {}
        onMediaStatusChanged: {
            if (root.pending >= 0 && (mediaStatus === MediaPlayer.LoadedMedia || mediaStatus === MediaPlayer.BufferedMedia)) {
                position = root.pending
                root.pending = -1
            }
        }
        onErrorOccurred: (error, text) => { root.started = false; root.failed(text || "Can't play this video") }
    }
    VideoOutput {
        id: out
        anchors.fill: parent
        visible: root.started
        fillMode: VideoOutput.PreserveAspectFit
    }
}
