import QtQuick
import Quickshell
import Quickshell.Io

// What the window shows, as the recorder command gives it: the recording being made (`recorder status --json`), the
// recordings in the folder (`recorder list --json`, newest first) and the microphone picked (`recorder config --json`).
// The commands that change something (record, pause, save, new, the mic) run here too, and print the state after them,
// so the window follows at once; a change from elsewhere (a key, the top bar, Claude) comes as `ipc refresh`
// (bin/recorder's changed), and the status is read again every few seconds all the same.
Item {
    id: store
    // The plugin's own command, by its path: the compositor's PATH may not have ~/.local/bin
    readonly property string command: Quickshell.shellDir + "/../bin/recorder"

    // --- The recording being made ---
    property string state: "idle"              // idle, recording, paused
    property bool told: false                  // the status has been read: idle is known, not only the start's own
    property string name: ""
    property string recMic: ""                 // the mic it records from ("" the default input)
    property real elapsedAt: 0                 // its seconds when the status was read…
    property real readAt: 0                    // …and when, so the clock runs on between two reads
    property real now: Date.now()
    readonly property bool idle: state === "idle"
    readonly property bool recording: state === "recording"
    // At most a few seconds past the last read: after a suspend Date.now() has jumped by the sleep, which the next read
    // (from the file, capture.py status) leaves out
    readonly property real elapsed: recording ? elapsedAt + Math.min(3000, Math.max(0, now - readAt)) / 1000 : elapsedAt
    Timer { interval: 250; repeat: true; running: store.recording; onTriggered: store.now = Date.now() }

    function clock(seconds) {
        const s = Math.floor(seconds), two = n => (n < 10 ? "0" : "") + n
        return s >= 3600 ? Math.floor(s / 3600) + ":" + two(Math.floor(s / 60) % 60) + ":" + two(s % 60)
                         : Math.floor(s / 60) + ":" + two(s % 60)
    }
    function applyStatus(st) {
        // Only a recording's state: a transcription's reply has one too (queued, running, cancelled), and taken as the
        // recording's it made the window the strip (#4785)
        if (!st || ["idle", "recording", "paused"].indexOf(st.state) < 0) return
        state = st.state
        name = st.name || ""
        recMic = st.mic || ""
        if (state !== "paused") resumeMic = ""
        elapsedAt = st.elapsed || 0
        readAt = now = Date.now()
        told = true
    }

    // --- The recordings ---
    property var recordings: []                // { name, path, duration, size, modified, transcript, exports }
    property string folder: ""
    property bool loaded: false
    property string error: ""
    property string picked: ""                 // the picked recording's name
    readonly property int index: recordings.findIndex(r => r.name === picked)
    readonly property var current: index >= 0 ? recordings[index] : null
    function step(d) {
        if (!recordings.length) return
        picked = recordings[Math.max(0, Math.min(recordings.length - 1, (index < 0 ? -1 : index) + d))].name
    }
    function pickAt(i) { if (i >= 0 && i < recordings.length) picked = recordings[i].name }

    // --- Settings (`recorder config --json`: folder, mic, model, language, transcribe_on_save) and what each
    // transcription model still needs (`recorder models --json`: {parakeet: {label, about, ready, missing}, whisper}) ---
    property var config: ({})
    property var models: ({})
    property string mic: ""                    // the microphone picked: Settings' mic, which a new recording takes
    readonly property string modelMissing: config.model && models[config.model] ? (models[config.model].missing || "") : ""
    function setConfig(key, value) {
        config = Object.assign({}, config, { [key]: value })
        act(["config", key, String(value === true ? "on" : value === false ? "off" : value)], c => {
            config = c
            if (key === "folder") refresh()
        })
    }
    function readSettings() { settings.running = true; modelReader.again() }

    // --- Transcriptions under way (`recorder transcriptions --json`: {name, state: queued|running|failed, done,
    // total, error}), read every second while there are any; one gone has written its transcript, so the list is
    // read again. A failure is told once ---
    property var jobs: []
    property var toldFailed: ({})
    property bool jobsRead: false              // one that failed before the window opened shows in its view only
    function job(name) { return jobs.find(j => j.name === name) || null }
    function transcribe(name) { act(["transcribe", "--", name], () => transcriber.again()) }
    function cancelTranscript(name) { act(["transcribe", "--cancel", "--", name], () => transcriber.again()) }

    // --- Reading ---
    function refresh() { status.again(); lister.again(); readSettings() }   // `recorder config` from elsewhere too
    // Quickshell has no folder watcher: the list is read again every few seconds too (Files, a sync, a terminal)
    Timer { interval: store.idle ? 5000 : 2000; repeat: true; running: true; onTriggered: status.again() }
    Timer { interval: 5000; repeat: true; running: true; onTriggered: lister.again() }
    Timer { interval: store.jobs.some(j => j.state !== "failed") ? 1000 : 5000; repeat: true; running: true; onTriggered: transcriber.again() }
    Component.onCompleted: { refresh(); readSettings(); transcriber.again() }

    Reader {
        id: status
        command: [store.command, "status", "--json"]
        onRead: data => store.applyStatus(data)
    }
    Reader {
        id: lister
        command: [store.command, "list", "--json"]
        onRead: data => {
            store.folder = data.folder || ""
            store.recordings = data.recordings || []
            store.loaded = true
            store.error = ""
            // The one picked stays picked; gone (trashed, renamed elsewhere), the newest
            if (store.index < 0) store.picked = store.recordings.length ? store.recordings[0].name : ""
        }
        onFailed: text => store.error = text
    }
    Process {
        id: settings
        command: [store.command, "config", "--json"]
        stdout: StdioCollector { onStreamFinished: { try { store.config = JSON.parse(text); store.mic = store.config.mic || "" } catch (e) {} } }
    }
    Reader {
        id: modelReader
        command: [store.command, "models", "--json"]
        onRead: data => store.models = data
    }
    Reader {
        id: transcriber
        command: [store.command, "transcriptions", "--json"]
        onRead: data => {
            const now = data.jobs || []
            if (store.jobs.some(j => j.state !== "failed" && !now.some(n => n.name === j.name))) lister.again()
            const told = Object.assign({}, store.toldFailed)
            for (const j of now) if (j.state === "failed" && !told[j.name + j.started]) {
                told[j.name + j.started] = true
                if (store.jobsRead) store.failed("Transcribing " + j.name + " failed: " + j.error)
            }
            store.toldFailed = told
            store.jobs = now
            store.jobsRead = true
        }
    }

    // --- Changing: one command at a time, the state after it applied; failed gets the command's own words. act's
    // then gets the command's answer (rename, trash: RecordingActions), its otherwise (if any) the failure, so a run of
    // several (the marked ones' trash) knows when the last is through ---
    signal failed(string text)
    signal saved(string name)                  // a recording was saved (Save, New): the window picks it
    property var queue: []
    property var reply: null                   // the running command's then
    property var replyFailed: null             // … and its otherwise
    readonly property bool busy: runner.running   // store_test.py steps on it: the next command once one is through
    function run(args) { act(args, null) }
    function act(args, then, otherwise) { queue = queue.concat([{ args: args, then: then, otherwise: otherwise }]); next() }
    function next() {
        if (runner.running || !queue.length) return
        // --json before a "--": after it every word is a recording's name, one named --json too (#4786)
        const args = queue[0].args, at = args.indexOf("--")
        runner.command = [store.command].concat(at < 0 ? args.concat(["--json"])
                                                       : args.slice(0, at).concat(["--json"], args.slice(at)))
        reply = queue[0].then
        replyFailed = queue[0].otherwise || null
        queue = queue.slice(1)
        runner.running = true
    }
    // A paused recording goes on from its own mic (plain record), as the bar's toggle does: Settings' mic would switch
    // one started elsewhere with another --mic (a rule, `recorder record --mic`) mid-recording. Only a mic picked here
    // while it is paused (pickMic) is one it goes on from.
    property string resumeMic: ""
    function record() {
        if (state === "paused") { run(resumeMic ? ["record", "--mic", resumeMic] : ["record"]); resumeMic = ""; return }
        run(mic ? ["record", "--mic", mic] : ["record"])
    }
    function pause() { run(["pause"]) }
    function toggle() { if (idle || state === "paused") record(); else pause() }
    function save() { if (!idle) run(["save"]) }
    function newOne() { if (idle) record(); else run(mic ? ["new", "--mic", mic] : ["new"]) }
    // A mic picked while idle or paused: Settings' mic, and a paused recording goes on from it
    function pickMic(node) {
        mic = node
        resumeMic = state === "paused" ? node : ""
        run(["config", "mic", node])
    }
    Process {
        id: runner
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            if (code !== 0) {
                store.failed(err.text.trim() || "recorder failed")
                if (store.replyFailed) store.replyFailed()
            }
            else {
                try {
                    const st = JSON.parse(out.text)
                    if (store.reply) store.reply(st)
                    store.applyStatus(st)
                    // saved: the recording save wrote ({ name, … }), null when nothing was heard
                    if (st.saved) { store.picked = st.saved.name; store.saved(st.saved.name) }
                    else if ("saved" in st) store.failed("Nothing was heard, so nothing was saved.")
                    if (st.transcribing) transcriber.again()      // not there when transcribing is off or not installed
                } catch (e) {}
                lister.again()
            }
            store.next()
        }
    }
}
