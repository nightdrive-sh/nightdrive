import QtQuick
import Qt.labs.folderlistmodel
import Quickshell.Io
import "Format.js" as Format

// The folder on show: Qt's FolderListModel reads it on a thread of its own and watches it, and rows is what the list
// shows, in Files' own order (Format.order: folders first, numbers counted) and narrowed by the filter (/), as plain
// objects { name, path, dir, size, modified }. The model's own sort is off: it has no natural order and keeps
// folders apart only by a flag. A change in the folder (a copy landing, another app's) comes back as a rebuild.
// The model leaves out a name that isn't UTF-8 (Latin-1 from an old USB stick, a Windows zip), and can't open a
// folder whose own path isn't: lib/listing.py lists and watches those (extra), and the rows have them too (#4900).
Item {
    id: root
    property string path: ""
    property bool showHidden: false
    property string sortBy: "name"          // name, modified, size, type
    property bool reversed: false
    property string filter: ""              // words in the name, case left aside
    property var rows: []
    property int total: 0                   // before the filter
    // The folder's path isn't UTF-8 (Format.raw): the model can't read it, and listing.py lists all of it
    readonly property bool raw: Format.raw(path)
    readonly property bool ready: raw ? extraPath === path : model.status === FolderListModel.Ready
    readonly property bool loading: (raw ? !ready : model.status === FolderListModel.Loading) || later.running
    signal changing()                       // rows are about to be set again (the window holds its view's place)
    signal rebuilt()

    FolderListModel {
        id: model
        folder: root.path && !root.raw ? Format.url(root.path) : ""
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
    readonly property string lister: Format.path(Qt.resolvedUrl("../lib/listing.py"))
    onPathChanged: list()
    Component.onCompleted: list()
    function list() {
        listing.running = false
        if (extraPath !== path) { extra = []; extraPath = ""; unmatched = {} }
        if (!path) return
        // --wire: Qt drops such a byte from argv
        // Format.raw here, not raw: in onPathChanged that binding still has the folder before's value (found in review)
        listing.command = ["python3", "-I", lister, "--wire", Format.wire(path)].concat(Format.raw(path) ? ["--all"] : [])
        listing.running = true
    }
    Process {
        id: listing
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.folder !== root.path) return       // a line of the folder left
                if (d.written) { root.written(d.written); return }
                if (!d.rows) return
                root.extra = d.rows.map(r => Object.assign(r, { modified: new Date(r.modified) }))
                root.extraPath = d.folder
                if (root.raw) root.rebuild(); else later.restart()
            }
        }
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
    onFilterChanged: rebuild()
    onSortByChanged: rebuild()
    onReversedChanged: rebuild()
    onShowHiddenChanged: later.restart()

    property var all: []
    // The folder whose rows these are. A change in it reads it again, and the model is Loading meanwhile with no rows
    // to give: a rebuild then emptied the list for a moment, and the pick went back to the top (#3415). The rows stay
    // until it is Ready; only another folder's are dropped at once.
    property string readPath: ""
    function rebuild() {
        if (later.running) later.stop()
        if (!ready && readPath === path && rows.length) return
        readPath = ready ? path : ""
        const out = []
        // No path (a window waiting for its first folder): no rows, not the working directory's, which "" lists
        if (ready && root.path) {
            for (let i = 0; !raw && i < model.count; i++) {
                const name = model.get(i, "fileName")
                if (name === "." || name === "..") continue
                out.push({ name: name, path: Format.join(root.path, name), dir: model.get(i, "fileIsDir"),
                           size: model.get(i, "fileSize"), modified: model.get(i, "fileModified") })
            }
            if (extraPath === path)
                for (const r of extra) if (showHidden || !r.name.startsWith(".")) out.push(r)
        }
        all = out
        total = out.length
        changing()
        const words = filter.trim().toLowerCase()
        rows = Format.order(words ? out.filter(r => r.name.toLowerCase().indexOf(words) >= 0) : out, sortBy, reversed)
        rebuilt()
        if (ready) matchWritten()
    }
}
