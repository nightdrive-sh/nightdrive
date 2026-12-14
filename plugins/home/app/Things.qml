import QtQuick
import Quickshell.Io
import "Blocks.js" as Blocks

// Everything on the pages that isn't a light (#5068): each one's state from the watch (lib/things.py), what is done to it
// (`nighthome do`, lib/act.py), and the sensors' curves and days. What opens or unlocks isn't done at once: nighthome answers with
// a question, which comes out as `asked` and is done with yes(). A switch, a number or a heating shows its new value at
// once, until Home Assistant's own comes; a lock, a cover, and what is named as a door wait for that.
QtObject {
    id: root
    required property string cmd
    property var states: ({})           // id → what the window shows: the watch's, or a change on its way
    property var real: ({})             // id → as the watch last had it
    property var busy: ({})             // ids with something on its way
    property var ran: ({})              // id → true for a moment after a scene, a script or a button ran
    property var curves: ({})           // id → a sensor's last day, [value or null, …]
    property DayStats daily: DayStats { cmd: root.cmd }      // the sensors shown as bars
    property var trusted: []            // the scripts that don't ask
    signal failed(string why)
    signal asked(var ask, var job)      // ask: { id, name, action, why, trustable } (lib/guard.py); job: for yes()
    readonly property int settleAfter: 5000     // ms after the last change: what Home Assistant says then is how it is

    function put(id, t) { const n = Object.assign({}, states); if (t) n[id] = t; else delete n[id]; states = n }
    function waits(id) { return queue.some(q => q.id === id) || (actor.running && actor.job.id === id) }
    // From the watch. One whose change is still on its way keeps showing that: an answer to the step before it would
    // take a heating turned up twice back to the first
    property var came: ({})
    function take(t) {
        const r = Object.assign({}, real); r[t.id] = t; real = r
        if (waits(t.id)) came[t.id] = true
        else put(t.id, t)
    }

    function usable(id) { const t = states[id]; return !!t && t.ok }
    // action: one of lib/act.py's, value: for set
    function act(id, action, value) {
        const t = states[id]
        if (!action || !usable(id)) return
        // A press again while the first is under way isn't a second one
        if (value === undefined && queue.concat(actor.running ? [actor.job] : []).some(q => q.id === id && q.action === action)) return
        if (!t.careful) {
            if (action === "on" || action === "off") put(id, Object.assign({}, t, { on: action === "on", state: action }))
            else if (action === "set") put(id, Object.assign({}, t, t.domain === "climate" ? { target: value } : { value: value }))
        }
        add({ id: id, action: action, value: value })
    }
    function press(id) { act(id, Blocks.press(states[id])) }
    // The question answered; trust: and don't ask about this script again
    function yes(job, trust) { add(Object.assign({}, job, { yes: true, trust: trust })) }

    // One at a time; a value waiting for the same thing is replaced by the newest
    property var queue: []
    function add(job) {
        queue = queue.filter(q => job.value === undefined || q.id !== job.id || q.action !== job.action).concat([job])
        mark()
        next()
    }
    function mark() {
        const b = {}
        for (const q of queue.concat(actor.running ? [actor.job] : [])) b[q.id] = true
        busy = b
    }
    function next() {
        if (actor.running || !queue.length) return
        const job = queue[0]
        queue = queue.slice(1)
        delete came[job.id]
        actor.job = job
        actor.command = [cmd, "do", job.id, job.action].concat(job.value === undefined ? [] : [String(job.value)],
                                                               job.yes ? ["--yes"] : [], job.trust ? ["--trust"] : [])
        actor.running = true
        mark()
    }
    function back(id) { put(id, real[id]) }
    property Process actor: Process {
        property var job: ({})
        stdout: StdioCollector { id: said }
        stderr: StdioCollector { id: why }
        onExited: code => {
            const j = job
            root.mark()
            if (code === 5) {
                let ask = null
                try { ask = JSON.parse(said.text).ask } catch (e) {}
                root.back(j.id)
                if (ask) root.asked(ask, j)
                else root.failed("nighthome: " + said.text)
            } else if (code !== 0) {
                root.back(j.id)
                root.failed(why.text.trim() || "nighthome failed (" + code + ")")
            } else {
                if (j.trust && root.trusted.indexOf(j.id) < 0) root.trusted = root.trusted.concat([j.id])
                if (j.action === "run") root.flash(j.id)
                if (root.came[j.id] && !root.waits(j.id)) root.back(j.id)
                settle.restart()
            }
            root.next()
        }
    }
    // A value Home Assistant didn't take as given (its own limits) is never told by the watch, as nothing changed
    property Timer settle: Timer {
        interval: root.settleAfter
        onTriggered: {
            const n = {}
            for (const id in root.states) n[id] = root.waits(id) || !root.real[id] ? root.states[id] : root.real[id]
            root.states = n
        }
    }
    function flash(id) { const r = {}; r[id] = true; ran = r; ranTimer.restart() }
    property Timer ranTimer: Timer { interval: 1800; onTriggered: root.ran = ({}) }

    function distrust(id) { truster.command = [cmd, "trust", id, "off"]; truster.running = true }
    property Process truster: Process {
        stdout: StdioCollector { onStreamFinished: { try { root.trusted = JSON.parse(text) } catch (e) {} } }
        stderr: StdioCollector { onStreamFinished: if (text.trim()) root.failed(text.trim()) }
    }

    // The curves of the page on show, read when it comes and every few minutes while it stays
    property var graphs: []
    onGraphsChanged: loadCurves()
    readonly property int curveEvery: 600000     // ms
    property bool curvesLate: false              // the page changed while the last ones were read
    function loadCurves() {
        if (!graphs.length) return
        if (historian.running) { curvesLate = true; return }
        curvesLate = false
        historian.command = [cmd, "history"].concat(graphs)
        historian.running = true
    }
    property Timer again: Timer { interval: root.curveEvery; repeat: true; running: root.graphs.length > 0; onTriggered: root.loadCurves() }
    // No curve is no failure worth a note: the reading beside it stands, and it is tried again
    property Process historian: Process {
        stdout: StdioCollector {
            onStreamFinished: { try { root.curves = Object.assign({}, root.curves, JSON.parse(text)) } catch (e) {} }
        }
        onExited: if (root.curvesLate) root.loadCurves()
    }
}
