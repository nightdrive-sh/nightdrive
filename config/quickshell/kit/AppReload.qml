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
            watcher.command = ["python3", "-I", Quickshell.shellDir + "/kit/reload_watch.py", Quickshell.shellDir,
                               String(store.asked)]
            watcher.running = true
        }
    }

    Process {
        id: watcher
        stdout: SplitParser {
            onRead: line => {
                if (line !== "changed") return
                console.info("AppReload: the app's files changed and settled, reloading")
                reload.reloading()
                store.asked = Date.now() / 1000
                Quickshell.reload(false)
            }
        }
        // The watcher gone (no python3, an error): Quickshell's own watcher again, rather than no reload at all. Not
        // on a reload, which takes this Process away with its generation and so never says it ended
        onExited: (code, status) => {
            console.warn("AppReload: reload_watch.py ended (" + code + "), Quickshell watches the files again")
            // false first: a failed reload sets the setting back to true without a word, and true over true would
            // change nothing
            Quickshell.watchFiles = false
            Quickshell.watchFiles = true
        }
    }
}
