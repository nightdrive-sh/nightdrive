import QtQuick
import Qt.labs.folderlistmodel
import Quickshell
import Quickshell.Io
import "Format.js" as Format

// The folder on show: Qt's FolderListModel reads it on a thread of its own and watches it, and rows is what the list
// shows, in Files' own order (Format.order: folders first, numbers counted) and narrowed by the filter (/), as plain
// objects { name, path, dir, size, modified }. The model's own sort is off: it has no natural order and keeps
// folders apart only by a flag. A change in the folder (a copy landing, another app's) comes back as a rebuild.
// The model leaves out a name that isn't UTF-8 (Latin-1 from an old USB stick, a Windows zip), and can't open a
// folder whose own path isn't: lib/listing.py lists and watches those (extra), and the rows have them too (#4900).
// It also says whether the folder is there, which the model doesn't (missing, #5823).
// A folder on a network drive is listing.py's whole: the model asks the disk in the window's own thread as well, and
// holds a lock the window waits for while its thread reads, so a drive that didn't answer stopped the window (#6171).
Item {
    id: root
    property string path: ""
    property bool showHidden: false
    property string sortBy: "name"          // name, modified, size, type
    property bool reversed: false
    property string filter: ""              // words in the name, case left aside
    property var rows: []
    property int total: 0                   // before the filter
    readonly property string drive: path ? Format.base(Mounts.driveOf(path)) : ""     // the network drive it asks, if any
    // The model can't read the folder (its path isn't UTF-8, Format.raw, or see whole) or must not (drive), and
    // listing.py lists all of it
    readonly property bool raw: byHelper(path)
    function byHelper(p) { return p !== "" && (Format.raw(p) || whole === p || Mounts.driveOf(p) !== "") }
    // A drive that hasn't answered for a moment: EmptyNote says so
    readonly property bool waiting: drive !== "" && !ready && slow
    property bool slow: false
    onWaitingChanged: if (waiting) rebuild()     // the folder before's rows aren't this one's
    Timer { interval: 1500; running: root.drive !== "" && !root.ready; onRunningChanged: if (running) root.slow = false; onTriggered: root.slow = true }
    readonly property bool ready: raw ? extraPath === path : model.status === FolderListModel.Ready
    readonly property bool loading: (raw ? !ready : model.status === FolderListModel.Loading || missing() && extraPath !== path) || later.running
    // The folder isn't there (deleted, its disk unmounted): no rows, and EmptyNote says so
    readonly property bool gone: path !== "" && extraPath === path && !there
    signal changing()                       // rows are about to be set again (the window holds its view's place)
    signal rebuilt()
    signal read()                           // built from the folder read again, not only narrowed or put in order

    // What the model is asked for, as the url it gives back: the two compare the same, whatever QUrl does to a path
    // (byHelper here, not raw: that binding may still have the folder before's value, and one look by the model at a
    // drive that doesn't answer is a hang)
    readonly property url wanted: path && !byHelper(path) ? Format.url(path) : ""
    // The model found no such folder: it is Null; but one set first, before it starts, it swaps for the working
    // directory and says Ready, so that folder's files were listed under a path that isn't there (#5823). True for a
    // moment as a folder is entered, too, and for some that are there: one with a # or ? in its name, one made
    // since. So listing.py has the last word, and lists one that is there itself (whole)
    function missing() {
        return path !== "" && !raw && (model.status === FolderListModel.Null
            || model.status === FolderListModel.Ready && String(model.folder) !== String(wanted))
    }
    property string whole: ""               // a folder found there that the model can't read
    FolderListModel {
        id: model
        folder: root.wanted
        showDirsFirst: false
        sortField: FolderListModel.Unsorted
        showHidden: root.showHidden
        showDotAndDotDot: false
        showOnlyReadable: false
        caseSensitive: false
    }
    // ⌘R: the folder read again. The model watches the folder's entries, not its files, so a file grown or touched
    // in place kept its old size and date, and setting the same folder again is a no-op. A change to its sort
    // (off all the same, see above) makes its thread list the folder anew, and the rows stay meanwhile (#4723).
    function reread() { model.sortReversed = !model.sortReversed; list() }

    // listing.py's rows (their time as a Date) and the folder they are of: one line now and one at each change
    property var extra: []
    property string extraPath: ""
    property bool there: true               // whether extraPath is a folder that is there
    // In Files itself a url beside this file is Quickshell's own (qs:), not a path: "" there, and listing.py never ran
    // (#5823). The url is for a test, whose shell is elsewhere and imports this folder as file:
    readonly property string lister: Format.path(Qt.resolvedUrl("../lib/listing.py")) || Quickshell.shellDir + "/../lib/listing.py"
    onPathChanged: list()
    // Mounted or unmounted under the folder on show, or found to be on a drive (Mounts.linked): the other one reads it from
    // here on, and the rows stay till then
    onDriveChanged: if (path && helper && helper.of === path && helper.whole !== byHelper(path)) { extraPath = ""; list() }
    Component.onCompleted: list()
    // A helper for each folder, none used again: one whose drive has begun to answer can't be ended, not even by SIGKILL,
    // until it has, and the next folder, on another disk maybe, would wait for it. It goes when it can
    property var helper: null
    function list() {
        const old = helper
        helper = null
        if (old) { if (old.running) old.running = false; else old.destroy() }
        if (extraPath !== path) { extra = []; extraPath = ""; unmatched = {} }
        if (!path) return
        // byHelper here, not raw: in onPathChanged that binding still has the folder before's value (found in review)
        const all = byHelper(path)
        // --wire: Qt drops such a byte from argv
        helper = helpers.createObject(root, { of: path, whole: all,
            command: ["python3", "-I", lister, "--wire", Format.wire(path)].concat(all ? ["--all"] : []) })
        helper.running = true
    }
    Component {
        id: helpers
        Process {
            id: one
            property string of: ""
            property bool whole: false
            stdout: SplitParser { onRead: line => { if (root.helper === one) root.listed(line) } }
            onExited: if (root.helper !== one) destroy()
        }
    }
    function listed(line) {
        let d
        try { d = JSON.parse(line) } catch (e) { return }
        if (d.folder !== path) return            // a line of the folder left
        if (d.drive) { Mounts.linked(path, d.drive); return }
        if (d.written) { written(d.written); return }
        // A chmod, or any change with no inotify left: the model may not see it, so it reads again (#5848)
        if (d.changed) { model.sortReversed = !model.sortReversed; return }
        if (!d.rows) return
        if (d.there && missing()) { whole = d.folder; list(); return }
        // Nothing to add to the rows already built, as in nearly every folder. Not built yet: the model may say
        // nothing more (back in the folder it had before a raw one), and this line is what builds them
        const same = readPath === path && !d.rows.length && !extra.length && there === d.there
        extra = d.rows.map(r => Object.assign(r, { modified: new Date(r.modified) }))
        there = d.there
        extraPath = d.folder
        if (same) return
        if (raw) rebuild(); else later.restart()
    }
    // Files written in place, which the model isn't told of: read again when a row's size or time is no longer the file's
    // (a new file's is mostly right already), so the grid draws a changed picture's thumbnail anew (#5785). Only the
    // model: list() would start the helper that says so again. One whose row hasn't come yet (a slow drive) waits for
    // it in unmatched; each is compared once, so a drive that gives odd times can't go round and round
    property var unmatched: ({})            // name → listing.py's row
    function written(files) {
        for (const f of files) unmatched[f.name] = f
        if (ready && readPath === path) matchWritten()
    }
    function matchWritten() {
        let stale = false
        for (const r of all) {
            const f = unmatched[r.name]
            if (!f) continue
            delete unmatched[r.name]
            // 1 ms: Python's and Qt's rounding of the file's time
            if (f.size !== r.size || Math.abs(f.modified - r.modified) > 1) stale = true
        }
        if (stale) model.sortReversed = !model.sortReversed
    }
    // Rows come and go one by one as a folder is read: one rebuild for the lot
    Timer { id: later; interval: 40; onTriggered: root.rebuild() }
    Connections {
        target: model
        function onCountChanged() { later.restart() }
        // Read through: the lot at once, not 40 ms on, so a new window's first frame has its files (#3822). Only for
        // this path's read: just after a step the model is still Ready with the folder before's rows
        function onStatusChanged() {
            if (model.status === FolderListModel.Ready && root.path && Format.path(model.folder) === root.path) root.rebuild()
            else later.restart()
        }
        function onDataChanged() { later.restart() }
    }
    onFilterChanged: if (readPath === path) narrow(); else rebuild()
    onSortByChanged: resort()
    onReversedChanged: resort()
    onShowHiddenChanged: later.restart()

    property var all: []                    // the folder's rows in order, before the filter
    // The folder whose rows these are. A change in it reads it again, and the model is Loading meanwhile with no rows
    // to give: a rebuild then emptied the list for a moment, and the pick went back to the top (#3415). The rows stay
    // until it is Ready; only another folder's are dropped at once.
    property string readPath: ""
    function rebuild() {
        if (later.running) later.stop()
        const known = gone || ready && !missing()
        if (!known && readPath === path && rows.length) return
        readPath = known ? path : ""
        const out = []
        // No path (a window waiting for its first folder): no rows, not the working directory's, which "" lists
        if (known && !gone && root.path) {
            for (let i = 0; !raw && i < model.count; i++) {
                const name = model.get(i, "fileName")
                if (name === "." || name === "..") continue
                out.push({ name: name, path: Format.join(root.path, name), dir: model.get(i, "fileIsDir"),
                           size: model.get(i, "fileSize"), modified: model.get(i, "fileModified") })
            }
            if (extraPath === path)
                for (const r of extra) if (showHidden || !r.name.startsWith(".")) out.push(r)
        }
        all = Format.order(out, sortBy, reversed)
        total = all.length
        narrow()
        if (known) { matchWritten(); read() }
    }
    // Another order or filter of the rows already read: the model isn't read again for them, nor for a letter in the
    // filter the rows sorted
    function resort() {
        if (readPath !== path) { rebuild(); return }
        all = Format.order(all, sortBy, reversed)
        narrow()
    }
    function narrow() {
        changing()
        const words = filter.trim().toLowerCase()
        rows = words ? all.filter(r => r.name.toLowerCase().indexOf(words) >= 0) : all
        rebuilt()
    }
}
