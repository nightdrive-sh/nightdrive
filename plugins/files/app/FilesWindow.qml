import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Format.js" as Format
import "Settle.js" as Settle
import "kit/SharedKeys.js" as Shared

// One of Files' windows (shell.qml keeps them): the places in the sidebar (Places, Sidebar), the folder's files in a
// list (Folder, FileList), the picked one in the preview at the right (Preview) and over the screen on Space
// (QuickLook). The keys are yazi's letters with the desktop's ⌘ keys beside them (FileKeys); the changes run
// lib/cli.py (Ops), each with Undo, and the clipboard is the desktop's (Clip). Files go out and come in by dragging too
// (FileDrag, the rows' DropAreas).
FloatingWindow {
    id: win
    AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
    required property var manager        // shell.qml: the windows, the cut they share, the one IPC goes to
    required property int key            // this window's in manager.windows
    property string startPath: ""         // where it opens, and the file picked there
    // Opened without a folder (Hyper F, the Launcher, ⌘N from the trash): the sidebar's first one, once Places has read it
    property bool startFirst: false
    property string startSelect: ""
    property bool startOpen: false        // and opened as ⏎ would (`files open-file`, no-app's: says no app opens it)
    property bool startExtract: false     // or unpacked beside itself (`files extract`: an archive from another app)
    // Or where it was before a restart, a crash or a reload on save (WindowPlace, #5905): in place of the above
    property var startKept: null
    WindowPlace { id: windowPlace; win: win }
    readonly property var place: windowPlace.place
    readonly property var side: windowPlace.side
    // Another app's Open or Save window (picker.qml, lib/portal.py): the request, and PickBar under the window
    property var pickRequest: null
    title: pickRequest ? pickRequest.title : "Files"
    implicitWidth: 1100
    implicitHeight: 720
    color: c.bg
    onClosed: { archive.leave(); leaveClaude(); manager.closed(win) }
    function leaveClaude() { claude.dropUnsent() }      // here or by ⌘Q (shell.qml)
    Component.onCompleted: {
        if (startKept) { places.loadCache(); windowPlace.resume(startKept); return }
        if (startPath) enter(startPath, startSelect)
        // The sidebar's last read, and so its first folder, at once (Places' cache); the fresh read checks it (onRead)
        places.loadCache()
        if (startFirst && places.cached) { cachedFirst = places.firstFolder(); enter(cachedFirst, "") }
        if (startOpen && startSelect) launch.open(startSelect)
        if (startExtract && startSelect) ops.extract(startSelect)
    }
    // The first read of the sidebar settles where a window opened without a folder starts; a read that failed falls to home
    Connections {
        target: places
        enabled: win.startFirst
        function onRead() {
            // enter() first: startFirst false would set path's binding to home, and so to "a folder came first"
            // From the cache: another first folder now (the one before taken away) only while the window is still there
            const first = places.firstFolder()
            if (!win.trashShown && (!win.path || (win.path === win.cachedFirst && first !== win.path))) win.enter(first, "")
            win.startFirst = false
        }
    }
    property string cachedFirst: ""      // the first folder the cache gave, while the window is still in it
    function openFile(p) { launch.open(p) }
    function extractFile(p) { ops.extract(p) }

    // The window last active is the one a folder from another app (IPC) goes to
    readonly property bool active: content.Window.active
    onActiveChanged: if (active) manager.last = win

    AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as the other apps' (#5898)
    readonly property QtObject look: c

    // The settings are the manager's, the same in every window (SettingsPanel)
    readonly property var settings: manager.settings
    function setting(key, value) { manager.setting(key, value) }
    property bool showSettings: false
    readonly property bool compact: settings.layout === "compact"
    readonly property int rowHeight: compact ? 30 : 40     // FileRow's; normal is near Nautilus's, easy to click

    // The grid (t, FileGrid): a folder's own choice (Views); the trash is always a list. The columns (t again,
    // ColumnView): this window's, not kept, over every folder's own list or grid; a search's results come from many
    // folders, so they show as the list, and so do the trash and an archive. t goes list, grid, columns, and back to
    // the list. tile is the thumbnails' square, + and − step it, the same in every window
    Views { id: views; dir: win.manager.configDir }
    property bool columnsOn: false
    readonly property bool columnsShown: columnsOn && !trashShown && !searching
    readonly property bool gridShown: !columnsShown && !trashShown && !inArchive && views.isGrid(path)
    function toggleView() {
        if (trashShown) return
        if (columnsOn) { columnsOn = false; if (!inArchive) views.set(path, false) }
        else if (inArchive) columnsOn = true      // an archive has no grid: the list, then the columns
        else if (gridShown) { columnsOn = true; views.set(path, false) }   // a search in the columns, and t after them: the list
        else views.set(path, true)
        Qt.callLater(() => { if (current >= 0) view.positionViewAtIndex(current, ListView.Contain) })
    }
    function showView(v) {           // "list", "grid", "columns" (IPC setView)
        columnsOn = v === "columns"
        if (!columnsOn && !trashShown && !inArchive) views.set(path, v === "grid")
    }
    readonly property var tiles: [96, 128, 192]
    readonly property int tile: tiles.indexOf(settings.tile) >= 0 ? settings.tile : 128
    function tileStep(d) { const i = tiles.indexOf(tile) + d; if (i >= 0 && i < tiles.length) setting("tile", tiles[i]) }
    Thumbs { id: thumbs; helperDir: Quickshell.shellDir + "/../lib"; rows: win.rows; on: win.gridShown; size: win.tile > 128 ? "x-large" : "large" }
    readonly property alias thumbs: thumbs
    readonly property var view: columnsShown ? columns.view : gridShown ? grid.view : list.view

    readonly property string helper: Quickshell.shellDir + "/../lib/cli.py"
    readonly property string home: Quickshell.env("HOME")
    readonly property int headerHeight: 36        // the kit's header buttons
    // The header's line stays where the sidebar's logo puts it (#4137), and the row is centred between the window's top
    // edge and that line, not level with the logo: Files' header has a line under it, where the other apps' have none,
    // so its row read low (Jari, #5168). room is the space above and below the row together
    readonly property int headerRoom: look.logoTop + 3
    readonly property int headerTop: Math.floor(headerRoom / 2)
    readonly property int headerPad: headerRoom - headerTop + 1     // below the row, the line's pixel counted

    // Where the window is: a folder, or the trash (its own rows, from cli.py trash-list)
    // Empty until the first folder is known, when startFirst: home shown first would flash by (#3819)
    property string path: startFirst ? "" : home
    property bool trashShown: false
    property var trashRows: []
    property var history: []             // folders before this one, for ⌥← (⌃⌘←)
    property var future: []              // and after it, for ⌥→
    Folder { id: folder; path: win.inArchive ? "" : win.path; onChanging: win.hold(); onRebuilt: win.settle(); onRead: win.previewAgain() }
    // Inside an archive (→ on one): its folders, read-only, the path going on below the archive's (Archive)
    Archive { id: archive; app: win; onChanging: win.hold(); onRebuilt: win.settle(); onFileChanged: win.previewAgain() }
    readonly property alias archive: archive
    readonly property bool inArchive: archive.file !== ""
    property alias showHidden: folder.showHidden
    property alias sortBy: folder.sortBy
    property alias reversed: folder.reversed
    property alias filter: folder.filter
    property bool filtering: false
    // The filter's scope, as the Mac's Finder has it: this folder (Folder narrows its rows), or all of home (Search, fd).
    // Outside home (a USB stick, /etc) home wouldn't help: there it is the folder and every one below it
    readonly property bool inHome: path === home || path.startsWith(home + "/")
    readonly property string searchRoot: inHome ? home : path
    Search { id: search; app: win; folder: win.searchRoot; words: win.filter; hidden: win.showHidden; onChanging: win.hold(); onRebuilt: win.settle() }
    property alias below: search.on
    property alias inContents: search.contents     // below, in the files' text rather than their names (rg, #3298)
    readonly property bool searching: !trashShown && search.active
    readonly property alias search: search
    property string placeDrag: ""         // the sidebar folder being dragged to another place in it
    readonly property bool loading: !trashShown && (inArchive ? archive.loading : searching ? search.running : folder.loading)
    // A picker's file type (PickBar's filter) leaves out the files of other types, never a folder
    readonly property var rows: pickBar.narrow(trashShown ? trashRows : inArchive ? archive.rows : searching ? search.rows : folder.rows)
    // The rows are the folder's on show: false for a moment after a step to another one, while it is read (ColumnView)
    readonly property bool fresh: trashShown || inArchive || searching || folder.readPath === path
    readonly property bool waiting: !trashShown && !inArchive && !searching && folder.waiting  // its network drive doesn't answer
    readonly property alias drive: folder.drive
    readonly property bool gone: !trashShown && !inArchive && !searching && folder.gone     // the folder isn't there (EmptyNote)

    property int current: -1
    property string keep: ""             // the path to pick once the rows come (one just made, the folder come up from)
    readonly property var picked: rows[current] || null
    property var marks: ({})            // path → true
    readonly property var marked: rows.filter(r => marks[r.path] === true)
    readonly property real markedSize: marked.reduce((n, r) => n + (r.dir ? 0 : r.size), 0)

    function go(p, select) {
        if (!p) return
        if (!trashShown && p === path) { if (select) pick(select); return }
        // No path yet (startFirst, a folder from IPC came first) is no step back: "" there is the trash
        if (trashShown || path) history = history.concat([trashShown ? "" : path]).slice(-100)
        future = []
        enter(p, select)
    }
    function enter(p, select) {
        trashShown = false
        endFilter()
        marks = ({})
        keep = select || ""
        current = -1
        shown = []
        archive.show(p)
        path = p
        // To the top, its margin in: positionViewAtBeginning() leaves the margin out, and the list jumped up by it and
        // back as a folder not read before came
        view.contentY = view.originY - view.topMargin
    }
    function back() { if (history.length) { const p = history[history.length - 1]; history = history.slice(0, -1); future = [trashShown ? "" : path].concat(future); p ? enter(p, path) : showTrash() } }
    function forward() { if (future.length) { const p = future[0]; future = future.slice(1); history = history.concat([trashShown ? "" : path]); p ? enter(p, "") : showTrash() } }
    // Up from a search's result is the folder it is in, with it picked
    function up() {
        if (trashShown) go(home, "")
        else if (searching && picked) go(Format.parent(picked.path), picked.path)
        else if (path !== "/") go(Format.parent(path), path)
    }
    // h ← at the top of a place go to the sidebar (#4129), as h steps out of a list to the sidebar in every app; below
    // one they go up a folder. The top is where the sidebar lights the folder's own row (a place, a bookmark, a disk),
    // / and the trash. A search's result goes up to its folder; ⌫ and ⌥↑ always go up
    readonly property bool atPlaceTop: !searching && !inArchive && (trashShown || path === "/" || places.entries.some(e => e.path === path))
    function out() { if (atPlaceTop && sidebarShown) toSide(); else up() }
    function goDownloads() { if (places.data.downloads) go(places.data.downloads, "") }
    function goEntry(e) {
        if (e.kind === "trash") { if (!trashShown) history = history.concat([path]); showTrash() }
        else if (e.kind === "device" && !e.path) acts.mount(e, p => go(p, ""))
        else go(e.path, "")
    }
    function showTrash() { archive.leave(); trashShown = true; endFilter(); marks = ({}); current = -1; shown = []; loadTrash() }
    function loadTrash() { trashReader.running = true }
    Process {
        id: trashReader
        command: ["python3", win.helper, "trash-list"]
        stdout: StdioCollector {
            onStreamFinished: {
                let d
                try { d = JSON.parse(text) } catch (e) { return }
                win.hold()
                win.trashRows = d.items.map(r => ({ name: r.name, path: r.path, dir: r.dir, size: r.size, modified: r.deleted, origin: r.origin, id: r.id }))
                win.settle()
            }
        }
    }
    function reload() { if (trashShown) loadTrash(); else if (inArchive) archive.read(); else folder.reread(); places.refresh(); previewAgain() }
    // The picked file's preview read again whatever its size and time say: its folder changed, maybe in what they don't
    // tell (whether it runs as a program), or an archive was left, and with it the copies taken out for the preview
    function previewAgain() { preview.again(); columns.again() }

    // The rows came (again): the one asked for (keep), else the same file stays picked, else the next row still there
    // in the place of those gone (Settle.place), and the view stays where it was (#3415). shown is the rows' paths as
    // last settled, which current indexes until then: by now rows is already the new set, so picked can't say what
    // was picked. A folder entered starts with none, and at the top.
    property var shown: []
    property real heldY: NaN
    property real heldAt: NaN            // the picked row's distance from the view's top, while it is in sight
    // Before the rows are set again (Folder, Search, the trash): a new model takes the view to the top. The picked
    // row keeps its place on screen (files added above it don't push it down), else the view its own
    function hold() {
        if (!isNaN(heldY)) return
        heldY = view.contentY
        const item = current >= 0 ? view.itemAtIndex(current) : null
        const at = item ? item.y - view.contentY : NaN
        heldAt = at >= 0 && at + item.height <= view.height ? at : NaN    // a row kept beyond the edge isn't in sight
    }
    function settle() {
        const paths = rows.map(r => r.path)
        const i = Settle.place(shown, current, paths, keep)
        if (!keep || paths[i] === keep) keep = ""
        let y = heldY
        const at = heldAt
        heldY = NaN; heldAt = NaN
        const again = shown.length > 0
        shown = paths
        current = i
        if (again && !isNaN(y)) {
            view.forceLayout()
            if (current >= 0 && !isNaN(at)) {
                view.positionViewAtIndex(current, ListView.Beginning)
                const item = view.itemAtIndex(current)
                if (item) y = item.y - at
            }
            const top = view.originY - view.topMargin
            view.contentY = Settle.scrollBack(y, top, view.contentHeight + view.topMargin + view.bottomMargin - view.height)
        }
        if (current >= 0) view.positionViewAtIndex(current, ListView.Contain)
        // Marks of files gone stay out of what the keys act on (marked only counts the rows there)
    }
    function pick(p) { keep = p; settle() }
    // ↓ ↑ j k: the row the pointer last moved onto, else on from the picked one, else the top one in sight
    // (AppLook.stepFrom, #4155)
    function move(d) { moveTo(c.stepFrom(view, current, d)) }
    function moveTo(i) {
        if (!rows.length) return
        current = Math.max(0, Math.min(rows.length - 1, i))
        view.positionViewAtIndex(current, ListView.Contain)
    }
    function page() { return gridShown ? grid.perPage : Math.max(1, Math.floor(view.height / (rowHeight + 1)) - 1) }
    function openAt(i) { current = i; openPicked() }
    // A click in the columns (ColumnRow, moved: it was in another column than the window's own): whether it was the
    // second of a double click, which opened the row clicked first. A row clicked in another column moves to the
    // window's own column at once, so the second click lands on whatever came under the pointer: after such a click,
    // any click soon after is the second one. In the window's own column it must be on the same row
    property var lastTap: null
    function columnTap(f, moved) {
        const now = Date.now(), t = lastTap
        lastTap = { file: f, at: now, moved: moved }
        if (!t || now - t.at > 400 || (!t.moved && t.file.path !== f.path)) return false
        lastTap = null
        openRow(t.file)
        return true
    }
    // An archive extracts beside itself (Ops, lib/unpack.py) on ⏎, e and a double click; → and l (look) go into it as
    // into a folder (Archive), and ⌘O (inApp) opens it in its app. A file in an archive shows in the big preview: it
    // isn't on disk to open, and y and p take it out
    function openPicked(inApp, look) { openRow(picked, inApp, look) }
    function openRow(f, inApp, look) {
        if (!f || trashShown) return
        if (f.dir) go(f.path, "")
        else if (pickRequest) pickBar.take(f)
        else if (f.member !== undefined) { if (!quick.open) quick.toggle() }
        else if (look && Format.isArchive(f.name)) { archive.look(f.path); go(f.path, "") }
        else if (!inApp && Format.isArchive(f.name)) ops.extract(f.path)
        else launch.open(f.path)           // a program asks first, a file no app opens says so (Launch)
    }
    function extractPicked() {
        if (readOnly()) return
        if (picked && !picked.dir && !trashShown && Format.isArchive(picked.name)) ops.extract(picked.path)
    }
    // What would change the folder on show, refused in words inside an archive
    function readOnly() { if (inArchive) archive.refuse(); return inArchive }

    // Marks (v, ⇧↑ ⇧↓, Ctrl-click, ⇧-click): the files the keys act on, else the picked one
    function setMark(p, on) { const m = Object.assign({}, marks); if (on) m[p] = true; else delete m[p]; marks = m }
    function toggleMarkAt(i) { const r = rows[i]; if (r) setMark(r.path, marks[r.path] !== true) }
    function toggleMark() { toggleMarkAt(current); move(1) }
    function markMove(d) { if (picked) setMark(picked.path, true); move(d); if (picked) setMark(picked.path, true) }
    function markRange(a, b) {
        const m = Object.assign({}, marks)
        for (let i = Math.min(a, b); i <= Math.max(a, b); i++) if (rows[i]) m[rows[i].path] = true
        marks = m
    }
    // ⇧-click marks the rows from the anchor to row i in place of the marks before, ⌘⇧-click (add) beside them, as
    // Finder and Nautilus do. The anchor is the row last picked by a click or the keys, and a ⇧-click leaves it, so a
    // second one changes the span. Indexes are the shown rows', so in a filter or a search's results only those count.
    property string anchor: ""
    property bool holdAnchor: false
    // rows[current], not picked: its binding may not have caught up yet when this runs
    onCurrentChanged: if (!holdAnchor) anchor = rows[current] ? rows[current].path : ""
    function markTo(i, add) {
        let a = rows.findIndex(r => r.path === anchor)
        if (a < 0) a = current >= 0 ? current : i
        if (!add) marks = ({})
        markRange(a, i)
        holdAnchor = true; current = i; holdAnchor = false
    }
    function markAll() { const m = {}; for (const r of rows) m[r.path] = true; marks = m }
    function selection() { return marked.length ? marked.map(r => r.path) : picked ? [picked.path] : [] }
    function selectionIds() { return marked.length ? marked.map(r => r.id) : picked ? [picked.id] : [] }
    function dragPaths(p) { return marks[p] === true ? marked.map(r => r.path) : [p] }
    // A plain click on the list's or grid's free space lets go of the marks and the picked row too, as Finder and
    // Nautilus do (#4949, #5189): nothing stays lit and the preview says nothing is picked. j k pick a row again from the
    // top one in sight (AppLook.stepFrom)
    function unpick() { marks = ({}); current = -1 }
    function letGo() {
        if (opCard.shown) opCard.close()
        else if (filter || filtering) endFilter()
        else if (marked.length) marks = ({})
        else if (clip.cut.length) manager.cut = []
        else if (pickRequest) pickBar.cancel()
    }

    // The filter (/, ⌘F): the field in the header narrows the rows as it is typed into. Its scope is this folder, with
    // below all of home by name, and with inContents too the text in home's files (f starts at the names, F at the text;
    // Tab, ⌘F again or a click on the scope in the field goes on to the next of the three)
    function startFilter(deep, text) {
        if (trashShown) return
        if (inArchive) deep = false        // an archive's folder is filtered, there's no search below it
        if (deep !== undefined) { below = deep; inContents = !!deep && !!text }
        else if (filtering && header.field.activeFocus) nextScope()
        filtering = true; header.field.text = filter; pane = "list"; header.field.forceActiveFocus()
    }
    // This folder → names below → text below → this folder
    function nextScope() {
        if (!below) below = true
        else if (!inContents) inContents = true
        else { below = false; inContents = false }
    }
    readonly property bool fieldFocused: header.field.activeFocus
    readonly property var filterField: header.field
    // The field keeps the keys: Tab's own move to the next item comes after this handler, so focus goes back once it has
    function toggleScope() { if (inArchive) return; nextScope(); if (filtering) { header.field.forceActiveFocus(); Qt.callLater(() => { if (filtering) header.field.forceActiveFocus() }) } }
    function endFilter() { filtering = false; filter = ""; below = false; inContents = false; header.field.text = ""; toList() }

    // s goes through the orders, S (or the same column's title again) turns it round
    readonly property var sorts: ["name", "modified", "size", "type"]
    function cycleSort() { sortBy = sorts[(sorts.indexOf(sortBy) + 1) % sorts.length]; reversed = false; say("By " + sortBy) }
    function sortOn(field) { if (sortBy === field) reversed = !reversed; else { sortBy = field; reversed = false } }

    function tilde(p) { return p === home ? "~" : p.startsWith(home + "/") ? "~" + p.slice(home.length) : p }
    function say(t, danger) { toast.show(t, { danger: !!danger }) }
    function offer(t, undo, danger) { toast.show(t, { action: "Undo", run: undo, danger: !!danger }) }

    Ops { id: ops; app: win; uploads: uploads }
    Uploads { id: uploads; app: win; jobs: ops.jobs }
    OpenWith { id: openWith; app: win }
    MailFiles { id: mailFiles; app: win }
    Clip { id: clip; app: win; shared: win.manager }
    Places { id: places; app: win }
    FileActions { id: acts; app: win; prompt: prompt; confirm: confirm }
    FileDrag { id: dragger; c: win.look }
    FileMenu { id: fileMenu; app: win }      // a right click (#4324)
    readonly property alias ops: ops
    readonly property alias opCard: opCard
    readonly property alias clip: clip
    readonly property alias places: places
    readonly property alias acts: acts
    readonly property alias drag: dragger
    readonly property alias dropLabel: dropLabel
    readonly property alias quick: quick
    readonly property alias pickBar: pickBar
    readonly property alias grid: grid
    readonly property alias toast: toast
    readonly property alias compress: compressPanel
    readonly property alias printing: printPanel
    readonly property alias info: infoPanel
    readonly property alias versions: versionsPanel
    readonly property alias openWith: openWith
    readonly property alias mailFiles: mailFiles
    readonly property alias fileMenu: fileMenu
    function changed(d) { acts.changed(d) }
    signal filesChanged()                // a change of this window's is done: its folders read again (Folder.again, #6176)
    onFilesChanged: folder.again()

    // Tab moves the keys between the sidebar and the list
    property string pane: "list"
    property int sideIndex: 0
    readonly property bool listFocused: listScope.activeFocus && pane === "list"
    // The filter's field is in the same focus scope: it lets go first, or the scope would hand the keys back to it
    // (and the next letters would filter by themselves)
    function toList() { pane = "list"; header.field.focus = false; listScope.forceActiveFocus() }
    function switchPane() {
        if ((pane === "side" || !sidebarShown) && pickBar.focusName()) pane = "list"   // Save's name, then the list again
        else if (pane === "list" && sidebarShown) toSide()
        else pane = "list"
    }
    function toSide() {
        const i = places.entries.findIndex(e => trashShown ? e.kind === "trash" : e.path === path)
        sideIndex = Math.max(0, i); header.field.focus = false; listScope.forceActiveFocus(); pane = "side"
        look.keyboard = true                 // the picked row's frame, as Tab's: the kit's moved() frames only arrows, j k
    }
    // Back to the list, in the place picked if it is another one (the trash shown isn't read again)
    function sideOpen() {
        const e = places.entries[sideIndex]
        if (e && !(e.kind === "trash" && trashShown)) goEntry(e)
        pane = "list"
    }
    // 1–9: the sidebar's rows by their place, from either pane (#4130)
    function pickPlace(i) { if (places.entries[i]) { sideIndex = i; sideOpen() } }
    // Ctrl ↑ ↓: the place before or after the one the window is in (below one: the nearest above it). A disk not mounted
    // is passed by: a step on the way isn't asking for it
    function stepPlace(d) {
        const all = places.entries, inside = e => e.path && (path === e.path || path.startsWith(e.path.replace(/\/$/, "") + "/"))
        let i = -1
        all.forEach((e, n) => { if (trashShown ? e.kind === "trash" : inside(e) && (i < 0 || e.path.length > all[i].path.length)) i = n })
        for (i += d; all[i] && all[i].kind === "device" && !all[i].path;) i += d
        pickPlace(i)
    }

    // ⌘Z runs the toast's Undo, never its other action: an app not found has Install (#4723)
    function undo() { if (!prompt.visible && !confirm.visible && !launch.visible && !(toast.action === "Undo" && toast.act())) ops.undo() }
    // A new window in the same folder (⌘N), as Nautilus does
    function newWindow() { if (inArchive) manager.open(Format.parent(archive.file), archive.file); else manager.open(trashShown ? "" : path, "") }

    // Claude beside the files (FilesClaude.qml, #5154), as in Notes, Mail and Calendar: ⌘J shows it, goes to it, and
    // from there hides it. The sidebar and the preview make way for it; a narrow window it covers
    property bool claudeShown: false
    readonly property bool claudeHere: claude.can && !claudeShown
    readonly property bool claudeCovers: claudeShown && width < 720
    readonly property bool claudeAsks: claude.ask !== null
    function showClaude(on) { claudeShown = on; if (on) Qt.callLater(claude.takeKeys); else toList() }
    function turnClaude() { claude.turn(claudeShown, on => showClaude(on)) }

    property var sidebarChoice: null
    readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= (claudeShown ? 1000 : 640)
    property var previewChoice: null
    // In the columns the preview is their last slot, wide enough in any window
    readonly property bool previewShown: previewChoice !== null ? previewChoice : columnsShown || width >= (claudeShown ? 1600 : 900)
    onSidebarShownChanged: if (!sidebarShown) pane = "list"
    // The columns the list has room for (FileRow, FileList): the size, then the time, give way first
    readonly property int listWidth: list.width
    readonly property int secondWidth: listWidth >= 520 ? (trashShown ? 180 : 72) : 0
    readonly property int thirdWidth: listWidth >= 400 ? 96 : 0

    RowLayout {
        id: content
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: opLines.top }
        spacing: 0
        AppPointer { c: win.look }

        Sidebar {
            id: sidebar
            Layout.preferredWidth: win.width < 800 ? 176 : 212
            visible: win.sidebarShown && !win.claudeCovers
            c: win.look
            app: win
            bottomMargin: 18
        }

        FocusScope {
            id: listScope
            visible: !win.claudeCovers
            Layout.fillWidth: true
            Layout.fillHeight: true
            // A picker's bar (PickBar) lies under the list, the preview and Claude, beside the sidebar, which goes down
            // to the window's bottom (#5560)
            Layout.bottomMargin: pickBar.implicitHeight
            focus: true
            FileKeys { win: win; c: win.look; list: listScope; sheet: sheet; goTo: placeJump }
            ColumnLayout {
                anchors.fill: parent
                spacing: 0
                PathHeader {
                    id: header
                    Layout.fillWidth: true
                    Layout.leftMargin: 10; Layout.rightMargin: 16      // the back arrow near the sidebar's edge
                    // Centred over its line (headerRoom)
                    Layout.topMargin: win.headerTop
                    Layout.preferredHeight: win.headerHeight
                    Layout.fillHeight: false        // a layout in a layout fills by default
                    c: win.look
                    app: win
                }
                // The header's line, under the list's part only: the sidebar has none
                Item { Layout.preferredHeight: win.headerPad - 1 }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: win.look.divider }
                Item { Layout.preferredHeight: win.columnsShown ? 0 : 10 }
                FileList { id: list; visible: !win.gridShown && !win.columnsShown; Layout.fillWidth: true; Layout.fillHeight: true; c: win.look; app: win }
                FileGrid { id: grid; visible: win.gridShown; Layout.fillWidth: true; Layout.fillHeight: true; c: win.look; app: win }
                ColumnView { id: columns; visible: win.columnsShown; Layout.fillWidth: true; Layout.fillHeight: true; c: win.look; app: win }
            }
        }

        Preview {
            id: preview
            visible: win.previewShown && !win.columnsShown && !win.claudeCovers
            Layout.preferredWidth: Math.min(340, Math.max(240, win.width * 0.26))
            Layout.fillHeight: true
            Layout.bottomMargin: pickBar.implicitHeight
            c: win.look
            app: win
        }

        // A card with room around it, as Calendar's; the whole window when it is narrow
        FilesClaude {
            id: claude
            visible: win.claudeShown && can
            Layout.fillWidth: win.claudeCovers
            Layout.preferredWidth: win.claudeCovers ? -1 : Math.round(Math.min(440, Math.max(300, win.width * 0.34)))
            Layout.fillHeight: true
            Layout.margins: 14
            Layout.bottomMargin: 14 + pickBar.implicitHeight
            win: win
            c: win.look
            toast: toast
            onHide: win.showClaude(false)
            onLeave: win.toList()
            // Asked while it is hidden: said once, and the button says it until it is answered
            onAskChanged: if (ask && !win.claudeShown) toast.show("Claude asks you something", { action: "Answer", run: () => win.showClaude(true) })
        }
    }

    PickBar { id: pickBar; c: win.look; app: win; behind: content; anchors.bottom: opLines.top; x: sidebar.visible ? sidebar.width : 0; width: parent.width - x; height: implicitHeight }

    // The copies under way where the sidebar, whose foot they are at (OpRow), isn't on show; no height without any
    Column {
        id: opLines
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        Repeater {
            model: ScriptModel { values: sidebar.visible ? [] : ops.shown }
            OpLine { width: opLines.width; c: win.look; app: win }
        }
    }
    OpCard { id: opCard; c: win.look; app: win }

    QuickLook { id: quick; c: win.look; app: win }       // a layer over the screen, not in the window

    PlaceJump { id: placeJump; c: win.look; app: win }
    KeySheet {
        id: sheet
        c: win.look
        groups: [
            { title: "Moving", keys: [Shared.line("move"), Shared.like("open", "→ ⏎  l  o", "Open: into a folder, a file in its app"), Shared.like("open", "→  l {on an archive}", "Look into it, read-only (⏎ extracts it)"), Shared.like("open", "⏎ {on a program}", "Asks: Run, Run in Terminal (⌘⏎)"), ["⇧O", "Open with: pick the app (⌘⏎: always)"], Shared.like("back", "← ⌫  h", "Up a folder (h ← at a sidebar place's top: the sidebar)"), Shared.line("ends"), Shared.line("jump", "The next file starting with it (more letters at once: a longer start)"), ["⌥← ⌥→", "Back, forward"], ["~  gh  gd", "Home, home, Downloads"], ["⌘L", "Go to a folder by its path"]] },
            { title: "Looking", keys: [["Space", "The big preview (↑ ↓ through the files, Space closes)"], ["p  ←  →", "In it, a sound or a video: play or pause, 5 s back or on"], ["←  →", "In it, a PDF: the page before, the next page"], ["i", "The preview at the right"], ["⇧I  ⌘I", "Info: whose it is, who may read or run it"], Shared.line("search", "Filter by name (Esc: all again)"), ["f  Tab", "Search all of home by name (Tab: in the text)"], ["⇧F", "Search the text in home's files (Tab: this folder)"], [".", "Hidden files"], ["⇧S  ,", "Sort by name, time, size, type; turn round"], ["t", "Thumbnails in a grid, columns, the list again"], ["+  −", "Larger, smaller thumbnails"], Shared.line("reload", "Read the folder again"), Shared.line("sidebar", "The sidebar"), Shared.line("settings", "Settings: Normal or Compact rows")] },
            { title: "Marking", keys: [Shared.like("select", "s", "Mark, and on to the next"), Shared.like("select", "⇧↑ ⇧↓", "Mark on the way"), Shared.like("select", "⌘A", "Mark all"), ["Ctrl-click", "Mark one (⌘-click moves the window)"], ["⇧-click  ⌘⇧-click", "Mark up to it, add up to it"], Shared.line("close", "No marks")] },
            { title: "Changing", keys: [Shared.line("copy", "Copy (pastes as the paths in a terminal)"), Shared.line("cut"), Shared.line("paste", "Paste here"), Shared.like("delete", "d  Del", "To the trash, after asking (⏎ yes, Esc no)"), Shared.like("delete", "⌘⌫", "To the trash at once (⌘Z brings it back)"), Shared.line("rename"), Shared.like("new", "n  a", "New file (end with / for a folder)"), Shared.line("newFolder"), ["z", "Compress: zip, tar.gz, tar.xz, tar"], ["m", "Mail: attached to a new message"], ["⌘P", "Print: the printer, copies, pages, two-sided"], Shared.like("open", "⏎  e", "Extract an archive here (⌘O: open it in its app)"), Shared.like(["copy", "paste"], "c {then} p", "In an archive: take files out, into a folder"), Shared.line("undo"), ["⇧V", "Previous versions, from the backup (the folder's own with nothing picked)"], ["Right-click  Menu  ⇧F10", "What can be done to it, or here"]] },
            { title: "Places", keys: [Shared.line("panes", "Sidebar, list"), Shared.like(["move", "open", "back", "close"], "j k  l o ⏎  h Esc {sidebar}", "Move, go there, back to the list"), Shared.line("goto", "Go to a place or a recent folder: a few letters, ⏎"), Shared.line("views", "The sidebar's places, by their place"), Shared.line("stepView", "The place before, after"), ["⌘N", "A new window, in this folder"], ["⇧T", "A terminal in this folder"], ["b", "Bookmark the picked folder, or not"], ["{Drag}", "Onto a folder or the sidebar: moved; onto another disk or from another app: copied"], ["{⌥ Drag}", "Copied"], ["{Drag between its rows}", "A folder stays in the sidebar there, a bookmark"], ["{Drag in the sidebar}", "A folder to another place, or to the other group"]] },
            { title: "Trash", keys: [["u", "Put back"], Shared.like("delete", "d", "Delete for good"), ["⌘⇧⌫", "Empty the trash"]] },
            { title: "Claude", keys: [Shared.line("claude", "Ask about the files open and selected; again, hide it"), ["⇧Tab", "To its proposals: ↑ ↓ a change, ⏎ accept, d drop"]] },
            Shared.group("Window", ["help", "quit"])
        ]
    }

    SettingsPanel { win: win; behind: content; onVisibleChanged: if (!visible) win.toList() }
    CompressPanel { id: compressPanel; app: win; behind: content }
    PrintPanel { id: printPanel; app: win; behind: content }
    InfoPanel { id: infoPanel; app: win; behind: content }
    VersionsPanel { id: versionsPanel; app: win; behind: content }
    AppPrompt { id: prompt; c: win.look; behind: content; onClosed: win.toList() }
    // A letter typed while it asks answers No: one still typing into what they think is a message field would
    // otherwise send the file away with the Enter that ends their line (#3711). Return and Enter still answer yes.
    AppConfirm {
        id: confirm; c: win.look; behind: content; visible: false; onAnswered: ok => acts.answered(ok)
        Keys.onPressed: e => { if (/\S/.test(e.text) && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) { e.accepted = true; acts.answered(false) } }
    }
    Launch { id: launch; app: win; c: win.look; behind: content }
    AppToast { id: toast; c: win.look }
    DropLabel { id: dropLabel; app: win; c: win.look }       // Move or Copy, as files are dragged over a folder
    // The mouse's back and forward buttons: the folders before and after, as ⌥← ⌥→ (#4947)
    AppMouseNav { enabled: content.enabled; canBack: win.history.length > 0; canForward: win.future.length > 0; onBack: win.back(); onForward: win.forward() }
}
