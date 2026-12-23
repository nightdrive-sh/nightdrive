import QtQuick
import Quickshell
import Quickshell.Io
import "restart.js" as Restart

// The sound engine (engine/, `nightstudio-engine serve`) as the window's child process: commands go to its stdin as JSON lines,
// its events come back on stdout (engine/docs/protocol.md). It lives as long as the window; one that dies is started again,
// and the song is sent to it anew (restarted). The window's other files only ever call send() and read the properties.
Item {
    id: eng
    // The engine built by install.sh, else a development build in the plugin's engine/ (bin/nightstudio sets STUDIO_ENGINE)
    readonly property string binary: Quickshell.env("STUDIO_ENGINE") || (Quickshell.env("HOME") + "/.local/bin/nightstudio-engine")
    readonly property int restartDelay: 1500
    // When the running engine started, and how many in a row ended soon after starting (restart.js: each waits longer)
    property real startedAt: 0
    property int quickEnds: 0
    // The protocol this window speaks (engine/docs/protocol.md › Its version): raised with PROTOCOL in engine/src/serve.rs
    readonly property int protocol: 14

    property bool ready: false
    // The engine's protocol differs (0 from one older than the version, #5184): built before an update, it would misread
    // the window's commands, so the window says so (Studio) instead of failing quietly
    property int engineProtocol: 0
    readonly property bool mismatch: ready && engineProtocol !== protocol
    property bool audioOk: false
    property string audioError: ""
    property string soundfont: ""
    property string soundfontPath: ""         // its file, as found
    property bool soundfontOwn: false         // one chosen (Studio's folder, STUDIO_SOUNDFONT), not the system's
    property var kits: []
    property var programs: []
    property var drumRows: []
    property var drumKeys: ({})             // each key the kits play → its row's key (#5379, music.js drumKey)
    property var midiPorts: []
    property real beat: 0
    property bool playing: false
    property bool counting: false            // recording's count-in under way (#5378)
    property real peak: 0
    // Each track's loudest sample since the last pos, by its id (the mixer's meters, #5322); emptied once pos events
    // stop coming (stopped and silent), so no meter stays lit
    property var levels: ({})
    // Recording onto an audio track (#5318): the sources there are ([{node, name, channels, monitor}]) and the
    // default's node, the armed track (-1: none) and its input's level, how long the take is so far (-1: none)
    property var inputs: []
    property string defaultInput: ""
    property int armed: -1
    property real inputPeak: 0
    property real takeSecs: -1
    // The take's file and where it began (once known): kept for a take whose engine ends before it is said recorded
    property string takePath: ""
    property real takeStart: NaN             // NaN until known (a take from beat 0 may start a hair before it)
    property string takeError: ""            // the disk refused the take (full): what is written stays
    // Messages and their bytes each way, for FramePerf's measurement (#5317)
    property int sent: 0
    property int sentBytes: 0
    property int heard: 0
    property int heardBytes: 0
    property var stats: null                  // the engine's last `stats` answer (bench_window.py, #5376)

    signal started()
    // Another SoundFont was found ({"cmd": "soundfont"}): every track's instrument is built anew when the song is sent
    signal rebanked()
    signal midi(var m)
    signal loaded(string path, var project)
    signal saved(string path)
    signal exported(string path)
    signal songs(var list)
    signal failed(string message)
    signal recordBegun()                      // its answer to record, when the take's file is open
    signal armAnswered(string error)          // the engine's answer to arm: "" or why it couldn't
    signal recorded(var m)
    signal peaks(var m)

    // Quitting: save and quit go to the engine in order, and the window ends once the engine has done them and exited
    // (it handles one command at a time), or after quitWait if it doesn't. Quitting at once could lose the save.
    property bool leaving: false
    readonly property int quitWait: 2000
    function quit() {
        leaving = true
        if (!proc.running) { Qt.quit(); return }
        send({ cmd: "quit" })
        quitTimer.start()
    }
    Timer { id: quitTimer; interval: eng.quitWait; onTriggered: Qt.quit() }

    function send(obj) {
        if (!proc.running) return
        const line = JSON.stringify(obj) + "\n"
        sent++; sentBytes += line.length
        proc.write(line)
    }

    function bank(m) {
        soundfont = m.soundfont || ""
        soundfontPath = m.soundfontPath || ""
        soundfontOwn = !!m.soundfontOwn
        kits = m.kits; programs = m.programs
    }

    function handle(line) {
        heard++; heardBytes += line.length + 1
        let m
        try { m = JSON.parse(line) } catch (e) { return }
        switch (m.ev) {
        case "pos":
            beat = m.beat; playing = m.playing; counting = m.counting === true; peak = m.peak
            levels = m.levels || {}
            quiet.restart()
            break
        case "midi": eng.midi(m); break
        case "midiPorts": midiPorts = m.ports; break
        case "ready":
            engineProtocol = m.protocol || 0
            audioOk = m.audio.ok
            audioError = m.audio.ok ? "" : (m.audio.error || "")
            bank(m)
            drumRows = m.drumRows
            drumKeys = m.drumKeys || {}
            ready = true
            eng.started()
            break
        case "soundfont": bank(m); eng.rebanked(); break
        case "loaded": eng.loaded(m.path, m.project); break
        case "saved": eng.saved(m.path); break
        case "exported": eng.exported(m.path); break
        case "songs": eng.songs(m.songs); break
        case "inputs": inputs = m.inputs || []; defaultInput = m["default"] || ""; break
        case "armed":
            armed = m.track === null || m.track === undefined ? -1 : m.track
            if (armed < 0) { inputPeak = 0; takeSecs = -1 }
            eng.armAnswered(m.error || "")
            break
        case "input":
            inputPeak = m.peak
            takeSecs = m.secs === null || m.secs === undefined ? -1 : m.secs
            takePath = m.path || ""
            takeStart = m.start === null || m.start === undefined ? NaN : m.start
            takeError = m.error || ""
            break
        case "recording": eng.recordBegun(); break
        case "recorded": takeSecs = -1; eng.recorded(m); break
        case "peaks": eng.peaks(m); break
        case "stats": stats = m; break
        case "error": eng.failed(m.message); break
        }
    }

    Timer { id: quiet; interval: 250; onTriggered: { eng.levels = {}; eng.peak = 0 } }

    Process {
        id: proc
        command: [eng.binary, "serve"]
        running: true
        stdinEnabled: true
        onRunningChanged: if (running) eng.startedAt = Date.now()
        stdout: SplitParser { onRead: line => eng.handle(line) }
        stderr: SplitParser { onRead: line => console.log("nightstudio-engine:", line) }
        onExited: code => {
            if (eng.leaving) { Qt.quit(); return }
            eng.ready = false
            eng.playing = false
            eng.counting = false
            // A new engine has no input open: the window arms the track again (AudioTakes)
            eng.armed = -1
            eng.inputPeak = 0
            if (code !== 0) eng.failed("The sound engine stopped (" + code + "): starting it again")
            const r = Restart.next(eng.restartDelay, Date.now() - eng.startedAt, eng.quickEnds)
            eng.quickEnds = r.quick
            again.interval = r.delay
            again.start()
        }
    }
    Timer { id: again; onTriggered: proc.running = true }
}
