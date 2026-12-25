import QtQuick
import Quickshell
import Quickshell.Io

// An app's place kept past the app itself (#5904): the page of the sidebar, the picked row, what is open and the
// scroll, so an update, a restart or a crash doesn't lose where you were. AppKeep has it over a reload of the app's
// files; this has that too (it holds an AppKeep) and writes the place to ~/.local/state/<name>/place.json as well.
//
// The app says what its place is, never how it is kept:
//   state   where it is now, as plain values (ids, a scroll): what a start after any exit but the user's own close gets
//   rest    what stays after the user closed the window themselves: the sidebar's choice, nothing open
// and puts back what `loaded(kept)` gives: the state, the rest, or null on a first start. What is gone meanwhile (a
// removed article) is the app's to tell: it opens the list it was in, and without that the first page.
//
// The two exits are the app's to tell apart, as only it knows whose they are: `close()` before its Qt.quit() when the
// window was closed or ⌘Q pressed, `leave()` when it was asked over IPC (kit/app.sh's restart). Any other end (a
// crash, a kill, the session's) says nothing, which is why the place on the disk counts as open until told otherwise.
Scope {
    id: root
    required property string name
    property var state: null
    property var rest: null
    // What only a reload of the app's files keeps, not the disk: text not saved yet, a window being written in. It comes
    // in `loaded(kept)` with the state's own
    property var more: null
    // Whether the window is on show, where the app can run without it (Mail for a message alone): nothing is written until
    // it is, and shown again after its close() the place counts as open again
    property bool shown: true
    onShownChanged: if (shown) open()
    // As AppKeep's: the place comes back later (rows read first), and the app calls done() then. Nothing is written
    // before, so a start cut short leaves the last place as it was
    property bool wait: false
    readonly property bool live: keep.live

    signal loaded(var kept)

    function done() { keep.done(); put(); settled.restart() }
    // The user's own close, or an exit that isn't. The first one said holds: quitting takes the window down, which can
    // say "closed" once more
    function close() { end(true) }
    function leave() { end(false) }
    // A window opened in an app that hadn't gone yet since the close() of its last one (Files' copy still under way)
    function open() { _ended = false; put() }
    // AppKeep's, for what the next window must hear if a reload comes before this one is live
    function amend(k) { keep.amend(k) }

    // A place that takes the app down as it opens would do so on every start. A start is counted on the disk until the
    // window has stood settleMs, and after maxTries in a row that didn't, the next one gets only the rest
    readonly property int settleMs: 5000
    readonly property int maxTries: 2
    property int _tries: 0
    property var _last: null        // what the file has: { closed, tries, rest, place }
    property string _written: ""
    property bool _ended: false

    function plain(v) { return v === undefined ? null : v }
    function write(d, now) {
        const text = JSON.stringify(d)
        // The last one always: another window of the app may have written its own over ours meanwhile (Tasks' Try)
        if (text === _written && !now) return
        _written = text
        _last = d
        // Before a quit the write is waited for, after the one under way, which would otherwise end up over it. Else
        // it goes on beside: a write waits for the disk, and a scroll with it
        if (now) { file.waitForJob(); file.blockWrites = true }
        // at: also what makes the text new to FileView, which doesn't write one it takes the file to have already
        // A file name that isn't UTF-8 has half a surrogate pair for its byte (Files), which the file's own UTF-8 can't
        // hold: written as an escape
        file.setText(JSON.stringify(Object.assign({}, d, { at: Date.now() }))
                         .replace(/[\ud800-\udfff]/g, ch => "\\u" + ch.charCodeAt(0).toString(16)) + "\n")
    }
    function put() {
        if (live && shown && !_ended) write({ closed: false, tries: _tries, rest: plain(rest), place: plain(state) }, false)
    }
    function end(closed) {
        if (_ended) return
        _ended = true
        saver.stop()
        _tries = 0
        // Closed before it was all back: the last place's own rest and state
        if (live) write({ closed: closed, tries: 0, rest: plain(rest), place: plain(state) }, true)
        else if (_last) write(Object.assign({}, _last, { closed: closed || _last.closed, tries: 0 }), true)
    }
    // At most a write a second, while something changes all the time too (a scroll): a crash loses that second
    onStateChanged: if (live && !_ended && !saver.running) saver.start()
    onRestChanged: if (live && !_ended && !saver.running) saver.start()
    Timer { id: saver; interval: 1000; onTriggered: root.put() }
    Timer { id: settled; interval: root.settleMs; onTriggered: { root._tries = 0; root.put() } }

    FileView {
        id: file
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/" + root.name + "/place.json"
        blockLoading: true          // before the app's first rows are laid out
        atomicWrites: true          // written beside and renamed: a crash meanwhile leaves the last one whole
        printErrors: false          // there is none on a first start
        onSaveFailed: e => {
            root._written = ""      // not there: the next change writes it again
            console.warn("AppPlace: " + file.path + " isn't written: " + FileViewError.toString(e))
        }
    }
    function read() {
        let d = null
        try { d = JSON.parse(file.text()) } catch (e) { return null }
        return d && typeof d === "object" && !Array.isArray(d) ? d : null
    }

    AppKeep {
        id: keep
        name: "appPlace:" + root.name
        wait: true
        state: root.more ? Object.assign({}, root.state, root.more) : root.state
        onLoaded: kept => {
            if (!kept) {
                const d = root.read()
                if (d) {
                    const tries = Number.isInteger(d.tries) ? d.tries : 0
                    kept = root.plain(d.closed || tries >= root.maxTries ? d.rest : d.place)
                    root._last = d
                    if (root.shown) {
                        root._tries = tries + 1
                        root.write(Object.assign({}, d, { tries: root._tries }), false)
                    }
                }
            }
            root.loaded(kept)
            if (!root.wait) root.done()
        }
    }

    // `<app> quit` (kit/app.sh) is the user's close: said before it asks the app to go
    IpcHandler { target: "place"; function close(): void { root.close() } }
}
