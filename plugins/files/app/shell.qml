import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit
import "Format.js" as Format

// Nightdrive Files: its windows (FilesWindow), one at the start and another on ⌘N, all in one Quickshell. They share the
// last cut (Clip), so files cut in one window and pasted in another move. Hyper F, the Launcher, `files DIR` and
// FileManager1 each open a new window (IPC newWindow), which Hyprland puts on the workspace the user is on, rather than
// bringing up one on another workspace (#3427). Closing the last one ends Files. The settings (⌘,) are
// here too, for every window (FilesSettings).
ShellRoot {
    id: shell
    property var cut: []                  // the paths of the last cut, while the clipboard still holds them (Clip)
    property var copying: null            // the c / x still taking the clipboard (ClipCopier), for every window
    readonly property Component copier: Component { ClipCopier {} }   // here, so a closed window doesn't end it
    property var windows: []              // [{ id, path, select, launch }]: what Variants makes a window for
    property var parting: []              // those closed while a drag out of them goes on: out of sight, until it is over
    // The open ones, for all that speaks to a window
    readonly property var shown: instances.instances.filter(w => windows.some(x => x.id === w.key))
    property int made: 0
    property var last: null               // the window last active

    FilesSettings { id: prefs }
    readonly property var settings: prefs.values
    readonly property string configDir: prefs.dir        // Views, the folders' own list or grid
    function setting(key, value) { prefs.set(key, value) }

    // launch: open the picked file as ⏎ would; unpack: unpack the picked archive (`files extract`, #3719)
    // kept: where a window was before a restart, a crash or a reload (AppPlace below)
    function open(path, select, launch, unpack, kept) {
        place.open()        // the last one closed while Files still took the clipboard
        looking.restart()
        made++
        windows = windows.concat([{ id: made, path: path || "", select: select || "", launch: !!launch, unpack: !!unpack, kept: kept || null }])
    }
    function closed(w) {
        if (windows.length === 1) place.close()     // the user's own close, said while the window is there to ask
        if (last === w) last = null
        if (w.ops.going) looking.restart()          // its copy goes on: the others' now
        // The file stays on the pointer though its window closes (#6348): the drag needs the window's items to its end
        if (w.drag.active) {
            parting = parting.concat(windows.filter(x => x.id === w.key))
            AppDrags.after(() => { parting = [] })
        }
        windows = windows.filter(x => x.id !== w.key)
        if (!windows.length) { looking.stop(); running.stop(); quit() }
    }
    // Files ends, but not while a c / x is still taking the clipboard: clipboard.py would die with it, leaving what was
    // there before, which p in another app then pastes (#4722). It ends once that copy has (a second or so), unless
    // a window opened meanwhile (ever: ⌘Q quits all the same). Nor while a file dragged out is still on the pointer.
    function quit(ever) {
        place.close()       // after a leave() (a restart) it says nothing
        for (const w of shown) w.leaveClaude()
        const end = () => {
            if (!ever && windows.length) return
            if (copying) copying.over.connect(() => { if (ever || !windows.length) Qt.quit() })
            else Qt.quit()
        }
        if (ever) end(); else AppDrags.after(end)
    }
    // Windows back from a restart or a crash: a folder asked for then (`files DIR` started Files) gets one of its own
    // beside them, not theirs
    property bool cameBack: false
    // Where IPC goes: the window last active, else the newest; with none open (closed while Quickshell stayed), a new one
    function go(path, select) {
        const all = shell.shown
        const w = cameBack ? null : last || (all.length ? all[all.length - 1] : null)
        if (w) w.go(path, select); else open(path, select)
    }
    // The same for a file to open as ⏎ would: no-app's, for a document no app opens (#3715)
    function goOpening(path) {
        const all = shell.shown
        const w = cameBack ? null : last || (all.length ? all[all.length - 1] : null)
        if (w) { w.go(Format.parent(path), path); w.openFile(path) } else open(Format.parent(path), path, true)
    }
    // The same for an archive to unpack beside itself: another app's, through `files extract` (#3719)
    function goExtracting(path) {
        const all = shell.shown
        const w = cameBack ? null : last || (all.length ? all[all.length - 1] : null)
        if (w) { w.go(Format.parent(path), path); w.extractFile(path) } else open(Format.parent(path), path, false, true)
    }
    // A change to the sidebar's folders (a bookmark, one moved) reaches every window's
    function placesChanged() { for (const w of shell.shown) w.places.refresh() }

    // The changes under way that no window here began (Running): a moment after the window, so it isn't slower to open
    readonly property alias running: running
    Running {
        id: running
        helper: Quickshell.shellDir + "/../lib/cli.py"
        onEnded: r => { const all = shell.shown, w = shell.last || all[all.length - 1]; if (w) w.ops.ended(r) }
    }
    Timer { id: looking; interval: 600; onTriggered: running.look() }

    // Every window's place, over a restart, an update and a crash (#5905) and Quickshell's reload on save (#4178): the
    // windows open again where they were, the one last active last, so it is in front. A first start opens one window,
    // and one after the user closed the last window opens at that one's place in the sidebar
    AppPlace {
        id: place
        name: "files"
        state: ({ windows: shell.shown.map(w => w.place), last: shell.shown.indexOf(shell.last) })
        rest: {
            const w = shell.last || shell.shown[shell.shown.length - 1]
            return w && w.side ? { windows: [w.side], rest: true } : null
        }
        more: ({ reload: true })
        onLoaded: kept => {
            const ws = kept && kept.windows ? kept.windows : []
            if (!ws.length) { shell.open("", ""); return }
            const order = ws.map((w, i) => i).filter(i => i !== kept.last)
            if (kept.last >= 0 && kept.last < ws.length) order.push(kept.last)
            for (const i of order) shell.open("", "", false, false, ws[i])
            shell.cameBack = !kept.reload && !kept.rest
        }
    }
    // Only for what started Files: a folder asked for later goes to the window last active
    Timer { interval: 5000; running: shell.cameBack; onTriggered: shell.cameBack = false }
    // `files restart` (kit/app.sh)
    IpcHandler { target: "leave"; function quit(): void { place.leave(); shell.quit(true) } }
    // A change to Files' QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}

    Variants {
        id: instances
        // One just closed is in both for a moment, and has to stay the same window
        model: shell.windows.concat(shell.parting.filter(p => !shell.windows.some(x => x.id === p.id)))
        FilesWindow {
            required property var modelData
            manager: shell
            key: modelData.id
            startPath: modelData.path
            startFirst: !modelData.kept && !modelData.path && !modelData.select
            startKept: modelData.kept
            startSelect: modelData.select
            startOpen: modelData.launch || false
            startExtract: modelData.unpack || false
        }
    }

    IpcHandler {
        target: "files"
        // A new window, the sidebar's first folder or the folder given (`files`, `files DIR` while Files runs)
        function newWindow(path: string): void { shell.open(path, "") }
        // A new window on the folder a file is in, the file picked (`files show FILE`, FileManager1's ShowItems)
        function newWindowShowing(path: string): void { shell.open(Format.parent(path), path) }
        // Into the window last active: for the first window, just started, which a new one would sit beside
        function openFolder(path: string): void { shell.go(path || Quickshell.env("HOME"), "") }
        // The folder a file is in, with the file picked (FileManager1's ShowItems, `files show`). Not "show" or
        // "open": qs ipc takes those for its own subcommands
        function showFile(path: string): void { shell.go(Format.parent(path), path) }
        // A new window with the file picked and opened as ⏎ would (`files open-file`: no-app, for a document no app
        // opens, so the window says so with Open with… and the app to install); openFileHere into the first window
        function newWindowOpening(path: string): void { shell.open(Format.parent(path), path, true) }
        function openFileHere(path: string): void { shell.goOpening(path) }
        // A new window with the archive picked and unpacked beside it, as ⏎ on it does (`files extract`: an archive
        // from another app, #3719); extractHere into the first window
        function newWindowExtracting(path: string): void { shell.open(Format.parent(path), path, false, true) }
        function extractHere(path: string): void { shell.goExtracting(path) }
        function refresh(): void { for (const w of shell.shown) w.reload() }
        // The window last active's marked files, else its picked one, as a JSON list (a name may hold a newline): what Ask Claude offers to attach
        // as Hyper Space opens it over Files (hypr/scripts/send-capture, #5156), read without touching the clipboard.
        // Nothing from the trash or inside an archive: their paths aren't files Claude could read
        function selection(): string {
            const all = shell.shown
            const w = shell.last || all[all.length - 1]
            if (!w || w.trashShown || w.inArchive) return "[]"
            return JSON.stringify(w.selection())
        }
        function openSettings(): void {       // the kit's `files settings`
            const all = shell.shown
            const w = shell.last || all[all.length - 1]
            if (w) w.openSettings()
        }
        // The window last active as a list, grid or columns, as t turns it (for tests and screenshots)
        function setView(view: string): void {
            const all = shell.shown
            const w = shell.last || all[all.length - 1]
            if (w) w.showView(view)
        }
    }
}
