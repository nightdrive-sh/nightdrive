import QtQuick
import Quickshell
import Quickshell.Io

// The better SoundFont's download (#5290), one for the whole picker: its offer shows in three places (a drum track's
// kits, an instrument track's families, no SoundFont at all), and each showing its own would let a second click start
// a second download while the first runs. soundfont_get.py does it (and takes a lock as well); done, the engine is told
// to look again ({"cmd": "soundfont"}), and the window sends the song, built anew with it (Studio.qml onRebanked).
Item {
    id: job
    required property QtObject engine
    property string script: Quickshell.shellDir + "/../soundfont_get.py"
    property real got: 0
    property string error: ""
    // Set at the click, not read from the process, which reports running only once it has started: a second click
    // meanwhile would start a second
    property bool busy: false

    function start() {
        if (busy) return
        error = ""; got = 0
        busy = true
        proc.running = true
    }

    Process {
        id: proc
        command: ["python3", "-I", job.script, "get"]
        stdout: SplitParser {
            onRead: line => {
                let m
                try { m = JSON.parse(line) } catch (e) { return }
                if (m.size) job.got = m.got / m.size
                if (m.error) job.error = m.error
                if (m.done && job.engine) job.engine.send({ cmd: "soundfont" })
            }
        }
        onExited: code => {
            job.busy = false
            if (code !== 0 && !job.error) job.error = "The download stopped (" + code + ")"
        }
    }
}
