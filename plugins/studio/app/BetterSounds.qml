import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// The offer of better recorded instruments (#5290): GeneralUser GS, downloaded only when the user clicks, into Studio's
// SoundFont folder (soundfont_get.py, which checks its checksum). Once it's there the engine is told to look again
// ({"cmd": "soundfont"}) and the song plays on with it, no restart. Shown while the engine plays a SoundFont from
// elsewhere (the system's FluidR3) or none; one the user put in the folder themselves is theirs, and no offer comes.
ColumnLayout {
    id: offer
    objectName: "betterSounds"
    required property QtObject c
    required property QtObject engine
    // Studio's SoundFont folder: the same as soundfont_get.py's and engine/src/sampled.rs's
    readonly property string folder: (Quickshell.env("XDG_DATA_HOME") || (Quickshell.env("HOME") + "/.local/share"))
        + "/nightdrive/studio/soundfonts/"
    property string script: Quickshell.shellDir + "/../soundfont_get.py"
    // Its size in words, as soundfont_get.py's FILES add up
    readonly property string size: "31 MB"
    property real got: 0
    property string error: ""
    readonly property bool busy: proc.running

    visible: engine !== null && engine.ready && !engine.soundfontPath.startsWith(folder)
    spacing: 6

    Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: offer.busy ? "Downloading GeneralUser GS… " + Math.round(offer.got * 100) + " %"
            : offer.error || "Better recorded instruments: GeneralUser GS, free for any music you make."
        font.family: offer.c.font; font.pixelSize: Theme.size.small
        color: offer.error && !offer.busy ? offer.c.danger : offer.c.dim
    }
    AppProgress {
        visible: offer.busy
        Layout.fillWidth: true
        c: offer.c
        value: offer.got
    }
    AppButton {
        visible: !offer.busy
        c: offer.c
        glyph: "download"
        label: (offer.error ? "Try again: " : "Download ") + offer.size
        tip: "Downloads GeneralUser GS into Studio's SoundFont folder, and the song plays on with it"
        tipAlign: "left"
        onClicked: offer.start()
    }

    function start() {
        if (busy) return
        error = ""; got = 0
        proc.running = true
    }

    Process {
        id: proc
        command: ["python3", "-I", offer.script, "get"]
        stdout: SplitParser {
            onRead: line => {
                let m
                try { m = JSON.parse(line) } catch (e) { return }
                if (m.size) offer.got = m.got / m.size
                if (m.error) offer.error = m.error
                if (m.done) offer.engine.send({ cmd: "soundfont" })
            }
        }
        onExited: code => { if (code !== 0 && !offer.error) offer.error = "The download stopped (" + code + ")" }
    }
}
