import QtQuick
import Quickshell
import Quickshell.Io

// Dictation's state, read from outside Voxtype (docs/dictation.md), for DictationToast. Voxtype's own OSD is off
// (config/voxtype/config.toml: [osd] enabled = false), but its daemon still keeps:
// - $XDG_RUNTIME_DIR/voxtype/state: idle, recording, streaming or transcribing, rewritten at each change, and
//   osd_suppressed beside it while a recording started with --no-osd runs;
// - $XDG_RUNTIME_DIR/voxtype/audio.sock: the mic's level frames. Quickshell can't read a Unix socket, so Voxtype's
//   voxtype-audio-bridge turns them into one JSON line each ({"peak":…,"rms":…,"vad":…}). It runs only while dictating.
// - $XDG_RUNTIME_DIR/dictate-remote, kept by Companion's server while Nightdrive's iOS app listens instead (the lid
//   closed, #3173: config/companion/lib/mic.py): waiting NAME, listening NAME, transcribing NAME. No level frames then.
// - $XDG_RUNTIME_DIR/dictate-mic: the microphone Voxtype records from with the lid closed (AirPods, a webcam: #4168,
//   hypr/scripts/dictate-mic), named on the card beside the level. Gone when it's the computer's own.
// Also plays the sound cues, like macOS dictation: rising once the mic is really listening, falling when it stops.
Item {
    id: dictation
    // No runtime dir: no paths, so nothing is read and it stays idle (no guessed /run/user/UID: another user's)
    readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR") || ""
    readonly property string dir: runtime && folderMade ? runtime + "/voxtype" : ""
    property bool folderMade: false
    readonly property string sounds: Quickshell.env("HOME") + "/.local/share/nightdrive/sounds/dictation/"
    property string daemonState: "idle"
    property bool suppressed: false
    property string remote: ""        // the app's dictation, as its file says; "" when it's Voxtype's
    readonly property string remoteStep: remote.split(" ")[0]
    // Which microphone listens: the app's device ("iPad"), or "" for the computer's own
    readonly property string source: remote ? (remote.split(" ").slice(1).join(" ") || "App") : ""
    property string localMic: ""      // Voxtype's microphone when it isn't the built-in one (the lid closed)
    readonly property string current: remote ? (remoteStep === "transcribing" ? "transcribing" : "recording") : daemonState
    readonly property bool busy: current !== "idle" && current !== ""
    readonly property bool shown: busy && (!suppressed || remote !== "")
    readonly property bool listening: current === "recording" || current === "streaming"
    readonly property bool transcribing: current === "transcribing"
    // The mic starts with a delay: waiting ("PLEASE WAIT") until the first non-silent frame arrives and 0.35 s has
    // passed, so the woken-up output plays the cue from its very start. After 3 s it's ready regardless.
    property bool audioReady: false
    readonly property bool waiting: listening && !audioReady
    property real listenStart: 0
    signal frame(real peak)

    function play(name) {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "file", sounds + name])
    }
    // The app says when it listens: that is its ready, and the rising cue
    onRemoteStepChanged: if (remoteStep === "listening") audioReady = true
    onAudioReadyChanged: if (audioReady && listening) play("listening.wav")
    onListeningChanged: {
        audioReady = false
        listenStart = Date.now()
        if (listening) { readyFallback.restart(); keepAwake.running = true; keepAwakeEnd.stop() }
        else { play("done.wav"); keepAwakeEnd.restart() }
    }

    // Voxtype's folder comes only with its daemon's first start, and FileView never notices a file whose folder wasn't
    // there when the watch began: installed while the shell runs, it had no card until a restart (#6154). So the folder
    // is made here first, and the watches begin after it.
    Process {
        running: dictation.runtime !== ""
        command: ["mkdir", "-p", dictation.runtime + "/voxtype"]
        onExited: dictation.folderMade = true
    }
    FileView {
        path: dictation.dir ? dictation.dir + "/state" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: dictation.daemonState = (text() || "idle").trim()
        onLoadFailed: dictation.daemonState = "idle"
    }
    // Created and removed rather than rewritten: there means hide the toast
    FileView {
        path: dictation.dir ? dictation.dir + "/osd_suppressed" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: dictation.suppressed = true
        onLoadFailed: dictation.suppressed = false
    }

    FileView {
        path: dictation.runtime ? dictation.runtime + "/dictate-remote" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: dictation.remote = (text() || "").trim()
        onLoadFailed: dictation.remote = ""
    }

    FileView {
        path: dictation.runtime ? dictation.runtime + "/dictate-mic" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: dictation.localMic = (text() || "").trim()
        onLoadFailed: dictation.localMic = ""
    }

    Process {
        id: bridge
        // ~/.local/bin, where docs/dictation.md installs it, isn't always in the shell's PATH
        command: ["sh", "-c", "PATH=\"$HOME/.local/bin:$PATH\" exec voxtype-audio-bridge 2>/dev/null"]
        running: dictation.busy && !dictation.remote
        stdout: SplitParser {
            onRead: line => {
                let o
                try { o = JSON.parse(line) } catch (e) { return }
                if (typeof o.peak !== "number") return
                dictation.frame(o.peak)
                if (dictation.listening && o.peak > 0 && Date.now() - dictation.listenStart >= 350)
                    dictation.audioReady = true
            }
        }
    }
    Timer { id: readyFallback; interval: 3000; onTriggered: dictation.audioReady = true }

    // During dictation (and 1.5 s after) silence plays, so the output doesn't go to sleep: otherwise the start of a
    // cue is lost while the device wakes up (ALSA, Bluetooth, the EasyEffects chain).
    Process {
        id: keepAwake
        command: ["sh", "-c", "exec pw-cat --playback --raw --format=s16 --rate=48000 --channels=1 - < /dev/zero"]
    }
    Timer { id: keepAwakeEnd; interval: 1500; onTriggered: keepAwake.running = false }
}
