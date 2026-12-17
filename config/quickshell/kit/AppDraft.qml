import QtQuick
import Quickshell
import Quickshell.Io

// What is written in the app and not yet saved or sent, kept on disk (kit/drafts.py) from a moment after the first key
// until it is saved, sent or thrown away (#5048): an event or a contact being written, a message's field, one that
// didn't go. AppKeep's memory goes with the process, so a crash, a kill or a closed window lost them. Text's files have
// their own (TextKeep, #5045), over the same drafts.py.
//
// One in the app's ShellRoot (or a Scope there, as AppKeep: a reload doesn't reach one inside a window, which has it
// back from the disk instead, its last second perhaps not). The app binds
// `value` to what isn't saved, as plain values, null when there is none: whatever isn't in it any more is gone from the
// disk too. `put(value, reloaded)` gets back what the last window left, returns true once the app has it (then it is in
// `value` from there on); false, or an error in it, leaves it on the disk for the next start. After a reload it gets
// this window's own, reloaded true, at once: an app whose AppKeep brings the same back says only whether it has.
// The app closes through quit(), which puts the last words on the disk first. One that waits for something before quit()
// (Calendar for an event being saved) sets `closing` meanwhile, so a reload then closes it all the same.
Scope {
    id: root
    required property string name               // the app's, a-z 0-9 -: its folder in ~/.local/state/nightdrive/drafts
    property var value: null
    required property var put
    // The app can take one now: an editor that holds one thing at a time says when it is free, and gets the next then
    property bool ready: true
    // value isn't whole yet, as the app's own AppKeep hasn't put back what the reload closed: nothing is written
    property bool wait: false
    // `<app> quit` and `restart` (kit/app.sh stop) end the app here, so its last words are kept; not the desktop's shell
    property bool inWindow: false               // it is inside a window (New task's), which a reload doesn't bring back
    property bool ipc: true
    property var leave: () => quit()            // an app with more to do before it goes (Story saves its text)
    signal failed(string why)

    property string draft: ""                   // this window's draft on the disk
    property string written: ""                 // its text there, "" for none, "?" not known
    property var waiting: []                    // [{ id, value, mine }]: the last windows', not in the app yet
    property var over: []                       // in the app and in value now: go once value is on the disk
    property bool loaded: false
    property bool taken: false                  // the last windows' have been read
    property bool quitting: false
    // On its way out. Kept over a reload, which came between (a task landing in the checkout) and left the app open,
    // its window back, after the user had closed it (#5075)
    property bool closing: false
    onClosingChanged: keepState()
    readonly property bool live: loaded && !wait
    readonly property int pause: 1000

    // From the first change, not the last, so writing on and on is kept too. Saved or sent (null): off the disk at once
    onValueChanged: { keepState(); if (value === null) now(); else if (!soon.running) soon.start() }
    onLiveChanged: if (live) { keepState(); Qt.callLater(deliver); soon.start() }
    onReadyChanged: if (ready) Qt.callLater(deliver)
    function now() { Qt.callLater(sync) }
    Timer { id: soon; interval: root.pause; onTriggered: root.sync() }

    AppKeep {
        id: keep
        name: "draft:" + root.name
        wait: true
        onLoaded: k => {
            if (k && k.closing) { root.closeNow(k); return }
            if (k) {
                root.draft = k.draft
                root.written = "?"              // a write under way went with the old window, done or not
                root.over = k.over
                root.waiting = k.waiting
                root.taken = k.taken
                if (k.value !== null) root.own = { value: k.value }
            }
            if (!root.draft) root.draft = root.fresh()
            root.loaded = true
            if (!root.taken) root.take()
            else Qt.callLater(root.deliver)
        }
    }
    function fresh() { return Qt.md5(Quickshell.processId + " " + Date.now() + " " + Math.random()) + ".json" }
    // This window's before a reload. Not kept again until it is in the app: value has none of it yet
    property var own: null
    function keepState() {
        if (!live || own) return
        keep.state = { draft: draft, over: over, waiting: waiting, taken: taken, value: value, closing: closing }
        keep.done()
    }
    // The reload came as the app was closing: what it had goes to the disk for the next start, and it quits. The app
    // gets nothing back, and `own` keeps sync() from writing the new window's nothing over it
    function closeNow(k) {
        own = { value: k.value }
        closing = quitting = true
        if (k.value === null) store.run(["drop", k.draft].concat(k.over))
        else store.run(["keep", k.draft, "--owner", String(Quickshell.processId)].concat(k.over.length ? ["--over"] : [], k.over),
                       (d, err) => { if (err) tellLost(err) }, JSON.stringify(k.value))
    }
    // The window is gone by then, so a notification
    function tellLost(err) { Quickshell.execDetached(["notify-send", "-a", "Nightdrive", "What you were writing is lost", err]) }

    function take() {
        store.run(["take", "--owner", String(Quickshell.processId)], (found, err) => {
            if (!found) { root.failed("Couldn't look for what wasn't saved last time: " + err); return }
            taken = true
            // One with this window's own number is from before a reload that came before this answer
            waiting = waiting.concat(found.filter(d => d.id !== draft && over.indexOf(d.id) < 0
                                                       && !waiting.some(w => w.id === d.id)))
            keepState()
            deliver()
        })
    }
    function give(v, reloaded) {
        try { return put(v, reloaded) === true } catch (e) { console.warn("AppDraft " + name + ": " + e + "\n" + e.stack); return false }
    }
    function deliver() {
        if (!live || quitting) return
        if (own) {
            const v = own.value
            own = null
            // The app hasn't got it back and can't take it now: it waits as the last window's do, under its old number
            if (!give(v, true)) { waiting = [{ id: draft, value: v }].concat(waiting); draft = fresh() }
        }
        while (ready && waiting.length) {
            const d = waiting[0]
            waiting = waiting.slice(1)
            if (give(d.value, inWindow && d.mine === true)) over = over.concat([d.id])
        }
        keepState()
        soon.start()
    }

    // The disk as value is now
    property bool failing: false
    function sync() {
        if (!live || own) return
        if (store.busy) { soon.start(); return }
        soon.stop()
        const text = value === null ? "" : JSON.stringify(value), gone = over
        if (text === written && !gone.length) return
        const then = (d, err) => {
            // Said once, not at every try, until one goes through (a full disk)
            if (err) {
                if (quitting) tellLost(err)
                else { if (!failing) failed("What you are writing couldn't be kept on disk: " + err); soon.start() }
                failing = true
                return
            }
            failing = false
            written = text
            over = over.filter(id => gone.indexOf(id) < 0)
            keepState()
            if ((value === null ? "" : JSON.stringify(value)) !== written) soon.start()
        }
        if (text) store.run(["keep", draft, "--owner", String(Quickshell.processId)].concat(gone.length ? ["--over"] : [], gone), then, text)
        else store.run(["drop", draft].concat(gone), then)
    }

    AppCli {
        id: store
        command: ["python3", "-I", Quickshell.shellDir + "/kit/drafts.py", root.name]
        failure: "kit/drafts.py didn't run."
    }

    // Quits once the disk has the last words; a disk that doesn't answer holds it 3 s at most
    function quit() {
        if (quitting) return
        quitting = closing = true
        go()
    }
    property int tries: 0                       // the write under way as it was asked, then one with the last words
    function go() {
        if (store.busy) return
        if (tries++ < 2) sync()
        if (!store.busy) Qt.quit()
    }
    Connections { target: store; enabled: root.quitting; function onBusyChanged() { if (!store.busy) Qt.callLater(root.go) } }
    Timer { running: root.quitting; interval: 3000; onTriggered: Qt.quit() }
    IpcHandler { target: "leave"; enabled: root.ipc; function quit(): void { root.leave() } }
}
