import QtQuick
import Quickshell
import Quickshell.Io

// The player for the media keys, a headset's buttons and whatever else pauses what plays (dictation): lib/mpris.py puts
// it on the session bus while the window is open, and says here what was asked of it. F7 and F9 skip as ← and → do: the
// next episode is Up Next's to start, and a skip is what a podcast's listener wants of them.
Item {
    id: root
    required property var player
    required property var covers
    required property int skipBack
    required property int skipOn
    // Between two episodes none is the store's: the last one stands until the next is, or a pause then would find no player
    readonly property var current: player.episode
    property var last: null
    onCurrentChanged: if (current) last = current
    readonly property var episode: current || (player.coming ? last : null)
    readonly property bool playing: player.playing || player.coming
    readonly property bool moving: player.playing && !player.loading
    readonly property string cover: { covers.count; return episode && episode.image ? covers.file(episode.image) : "" }
    // Whatever of this changes is told at once. The place while it plays only now and then, as the helper counts on from
    // it; while it doesn't, another device may move it
    readonly property string what: JSON.stringify(episode ? [episode.id, episode.title, episode.podcast, cover, player.duration, playing, moving, playing ? 0 : player.position] : null)
    onWhatChanged: Qt.callLater(tell)
    onEpisodeChanged: if (episode && episode.image) covers.want(episode.image)

    function tell() {
        if (!proc.running) return
        const e = episode
        proc.write(JSON.stringify(e ? { id: e.id, title: e.title || "", podcast: e.podcast || "", cover: cover, secs: player.duration, at: player.position,
                                        playing: playing, moving: moving } : null) + "\n")
    }
    Timer { interval: 5000; repeat: true; running: root.moving; onTriggered: root.tell() }
    Connections { target: root.player; function onSought() { Qt.callLater(root.tell) } }

    Process {
        id: proc
        running: true
        command: ["python3", Quickshell.shellDir + "/../lib/mpris.py"]
        stdinEnabled: true
        onStarted: root.tell()
        stdout: SplitParser {
            onRead: line => {
                const [what, secs] = line.split(" "), p = root.player
                switch (what) {
                case "play": if (!root.playing) p.play(); break
                case "pause": p.pause(); break
                case "toggle": p.toggle(); break
                case "next": p.skip(root.skipOn); break
                case "previous": p.skip(-root.skipBack); break
                case "seek": p.skip(Number(secs)); break
                case "to": p.seek(Number(secs)); break
                }
            }
        }
        stderr: SplitParser { onRead: line => console.warn("mpris.py: " + line) }
    }
}
