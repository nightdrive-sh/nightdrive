import QtQuick
import Quickshell
import Quickshell.Io

// An app's reload on a change to its QML, once the change is whole (#3821). Quickshell's own watcher reloads on every
// write, so a `git apply`, a checkout or `nightdrive update` rewriting the app's files one by one reloaded it on each
// half-changed set: a file torn mid-write, a component newer than the one using it. The window went through dozens of
// reloads, most of them failing with Quickshell's "Config reload failed" popup, and could end on a mix of old and new
// files that was neither. Here Quickshell's watcher is off and kit/reload_watch.py says when the files have settled
// (quiet for a second, no git command writing them): then the window reloads once, on the new code, keeping its place
// through AppKeep. Should the finished code itself not load, Quickshell keeps the window on what it ran and its popup
// says why, once.
//
// A reload that fails while a file is gone for a moment also lost Quickshell's watch on that file, so the bar stayed on
// the old version and later saves of the file did nothing (#6088): the desktop's own shell.qml has one too.
//
// One in each app's shell.qml, beside its windows: `AppReload {}`. Tests: reload_sandbox_test.py and, for the desktop's,
// ../shell_reload_sandbox_test.py (in the sandbox).
Scope {
    id: reload

    // While true a reload waits (the desktop's launcher is open, #6380), at most holdMax: something left open mustn't keep
    // the old code running for good. After it ends the reload still waits holdAfter, for the last thing done there (a
    // setting being written) to finish, and for it to be opened again at once
    property bool hold: false
    property int holdMax: 5 * 60 * 1000
    property int holdAfter: 1500
    property bool held: false
    property bool checking: false             // the hold is over: reload once the files are settled now, too
    property bool overdue: false              // holdMax has passed: whatever is open
    function ask() {
        if (hold && !overdue) {
            if (!held) console.info("AppReload: waiting to reload until what is open closes")
            held = true
            checking = false
            if (!longest.running) longest.start()
        } else if (!held || checking) now()   // else what was open has just closed, and check() comes after holdAfter
    }
    // The files settled when the hold began, but another landing may be writing them now: the watcher, started again, says
    // when they are settled the same way as ever
    function check() {
        checking = true
        if (watcher.running) { watcher.again = true; watcher.running = false }     // goes on in onExited
        else watcher.watch(true)
    }
    function now() {
        held = checking = overdue = false
        longest.stop()
        after.stop()
        console.info("AppReload: the app's files changed and settled, reloading")
        reloading()
        store.asked = Date.now() / 1000
        Quickshell.reload(false)
    }
    onHoldChanged: if (held) { if (hold) after.stop(); else after.restart() }
    Timer { id: after; interval: reload.holdAfter; onTriggered: reload.check() }
    Timer { id: longest; interval: reload.holdMax; onTriggered: { reload.overdue = true; after.stop(); reload.check() } }

    // Right before the reload: an app that doesn't write its AppKeep on each key (Text) does it now
    signal reloading()

    Component.onCompleted: Quickshell.watchFiles = false

    // No "Config reloaded" popup after a reload that worked: the popup is an engine generation of its own, and while it
    // lasts (2 s, longer when its fade is held up) the app answers IPC "Not ready" and a `qs kill` crashes it on the way
    // out (#5291). A failed reload still shows its popup, which says why.
    Connections {
        target: Quickshell
        function onReloadCompleted() { Quickshell.inhibitReloadPopup() }
    }

    // When the reload was asked for, kept into the reloaded code: a file written after it, while Quickshell was
    // reading the files, came before this generation's watcher and is reloaded once it settles. 0 on a first start
    PersistentProperties {
        id: store
        reloadableId: "appReload"
        property real asked: 0
        onLoaded: {
            watcher.watch(false)
        }
    }

    Process {
        id: watcher
        property bool again: false
        function watch(pending) {
            command = ["python3", "-I", Quickshell.shellDir + "/kit/reload_watch.py", Quickshell.shellDir, String(store.asked)]
                .concat(pending ? ["pending"] : [])
            running = true
        }
        stdout: SplitParser {
            onRead: line => { if (line === "changed") reload.ask() }
        }
        // The watcher gone (no python3, an error): Quickshell's own watcher again, rather than no reload at all. Not
        // on a reload, which takes this Process away with its generation and so never says it ended
        onExited: (code, status) => {
            if (again) { again = false; Qt.callLater(() => watcher.watch(true)); return }     // check()'s doing
            console.warn("AppReload: reload_watch.py ended (" + code + "), Quickshell watches the files again")
            // false first: a failed reload sets the setting back to true without a word, and true over true would
            // change nothing
            Quickshell.watchFiles = false
            Quickshell.watchFiles = true
            if (reload.held) reload.now()       // the change held back is known only here
        }
    }
}
