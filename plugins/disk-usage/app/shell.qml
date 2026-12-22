import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Fmt.js" as Fmt
import "kit/SharedKeys.js" as Shared

// Disk Usage: what takes up the space in a place (Home, the system disk, a folder you choose), folder by folder, biggest
// first. lib/scan.py walks it and keeps the result, so the window opens on the last scan at once; Clean up empties what
// is safe to (CleanPanel, lib/clean.py). This file holds the tree on show, where in it you are, and the keys.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Disk Usage"
        implicitWidth: 1060
        implicitHeight: 720
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        readonly property QtObject look: c
        readonly property alias scanner: scanner

        // The split bar's five colours, in this order (checked for colour blindness against the window's dark ground),
        // and the rest's. They name the entries, not their sizes, so they stay out of the theme's state colours.
        readonly property var colours: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]
        readonly property color rest: Qt.rgba(c.dim.r, c.dim.g, c.dim.b, 0.4)
        readonly property real closerShare: 0.25     // a folder whose smaller items are this much of it gets a closer look
        readonly property real closerMin: 1e6        // …if it is at least this big (bytes)

        property var place: null            // the place on show: { name, path, glyph, disk, total?, scanned? }
        property string placePath: ""
        readonly property string placeName: place ? place.name : placePath.split("/").pop() || "/"
        property var scan: null             // its scan (scan.py): { path, scanned, took, total, files, unreadable, disk, tree }
        readonly property var tree: scan ? scan.tree : null
        property var trail: []              // the folders from the place down to the one on show
        // The folders below the one on show that you came up from, nearest first: forward (the mouse's forward button,
        // #4947) goes down them again. Entering another folder, another place or a new scan forgets them.
        property var ahead: []
        readonly property var here: trail.length ? trail[trail.length - 1] : null
        // The tree's folders change in place (a closer look's detail, an entry gone to the Trash): changed() tells the
        // bindings, which would otherwise see the same folder and not look again
        property int revision: 0
        function changed() { revision++ }
        readonly property var rows: { revision; return here && here.c ? here.c.slice() : [] }
        readonly property real hereSize: { revision; return here ? here.s : 0 }
        property int current: 0
        property int hot: -1                // the row whose split bar segment is under the pointer
        property var graftNode: null        // the folder a closer look is for
        readonly property bool scanning: scanner.busy && (scanner.graft || scanner.path === placePath)

        // The five biggest entries take the palette's colours (the folded smaller items never do), the rest the quiet one
        readonly property var tints: tintsOf(rows)
        function tintsOf(list) {
            let n = 0
            return list.map(r => r.k === "o" || n >= colours.length ? rest : colours[n++])
        }
        // From rows alone, not from tints: read in the same change, tints may still be the last folder's
        readonly property var parts: {
            const p = [], t = tintsOf(rows)
            let shown = 0
            rows.forEach((r, i) => { if (t[i] !== rest) { p.push({ s: r.s, color: t[i], index: i }); shown += r.s } })
            if (hereSize - shown > 0) p.push({ s: hereSize - shown, color: rest, index: -1 })
            return p
        }
        property int tick: 0                // the minutes, for "scanned 5 min ago"
        Timer { interval: 60000; running: true; repeat: true; onTriggered: win.tick++ }
        readonly property string summary: {
            revision
            if (!here || !scan) return ""
            const files = Fmt.plural(here.i, "file", "files")
            if (trail.length > 1) return files + "  ·  " + Fmt.percent(here.s, tree.s) + " of " + placeName
            const d = scan.disk
            return files + "  ·  " + Fmt.percent(here.s, d.size) + " of the " + Fmt.bytes(d.size) + " disk, " + Fmt.bytes(d.free) + " free"
        }
        readonly property string scanNote: {
            tick
            if (!scan || scanning) return ""
            return "Scanned " + Fmt.ago(scan.scanned) + (scan.took >= 1 ? " in " + Math.round(scan.took) + " s" : "")
                + (scan.unreadable ? "  ·  " + Fmt.plural(scan.unreadable, "folder", "folders") + " couldn't be read (not yours)" : "")
        }

        // What just happened, in the kit's toast at the top (a failure in the danger colour)
        function say(t, failed) { toast.show(t, { danger: !!failed }) }

        // The path of the folder at depth d of the trail, or of an entry of the folder on show
        function pathAt(d) {
            let p = scan.path
            for (let i = 1; i <= d; i++) p = (p === "/" ? "" : p) + "/" + trail[i].n
            return p
        }
        function pathOf(i) {
            const base = pathAt(trail.length - 1), r = rows[i]
            return i < 0 || !r || r.k === "o" ? base : (base === "/" ? "" : base) + "/" + r.n
        }

        function openPlace(p) {
            if (!p || p.path === placePath && scan) return
            scanner.cancel()
            place = p; placePath = p.path
            scan = null; trail = []; ahead = []; current = 0
            scanner.load(p.path)
        }
        function pickPlace(i) { if (i >= 0 && i < scanner.places.length) openPlace(scanner.places[i]) }
        // Ctrl ↑ ↓: from the place on show, or with the keys in the sidebar from the row picked there, which goes along
        function stepPlace(d) {
            const i = (pane === "side" ? sideIndex : scanner.places.findIndex(p => p.path === placePath)) + d
            if (i >= 0 && i < scanner.places.length) { pickPlace(i); sideIndex = i }
        }
        // A path from outside (`disk-usage PATH`, Choose a folder): its place if it is one, else a folder of your own
        function openPath(path) {
            const p = scanner.places.find(x => x.path === path)
            if (p) { openPlace(p); return }
            scanner.remember(path)
            openPlace({ name: path.split("/").pop() || "/", path: path, glyph: "folder", chosen: true })
        }
        // How far it is: by the last scan's size, or a whole disk's used space; a folder's first scan can't tell
        function scanPlace() {
            const disk = placePath === "/" && place && place.disk ? place.disk.used : 0
            scanner.scan(placePath, false, scan ? scan.total : disk)
        }
        function rescan() { if (placePath && !scanner.graft) scanPlace() }
        function stopScan() { scanner.cancel(); if (!scan) say("Stopped: ⌘R scans again") }

        function parse(json) {
            try { return json ? JSON.parse(json) : null } catch (e) { console.warn("scan.py: " + e); return null }
        }
        // A new scan of the place keeps you in the same folder, as far as it is still there
        function show(d) {
            const names = trail.slice(1).map(n => n.n), keep = here ? (rows[current] || {}).n : undefined
            scan = d
            const t = [d.tree]
            for (const n of names) {
                const next = (t[t.length - 1].c || []).find(k => k.k === "d" && k.n === n)
                if (!next) break
                t.push(next)
            }
            trail = t
            ahead = []
            current = Math.max(0, rows.findIndex(r => r.n === keep))
        }

        Scanner {
            id: scanner
            onLoaded: (path, json) => {
                if (path !== win.placePath) return
                const d = win.parse(json)
                if (d) win.show(d)
                else win.scanPlace()
            }
            onFinished: (path, json, graft) => {
                const d = win.parse(json)
                if (!d) return
                if (graft && win.graftNode) {
                    // Looked at only once it has come: a closer look stopped on the way is made again next time
                    win.graftNode.looked = true
                    win.graftNode.c = d.tree.c
                    win.graftNode = null
                    win.changed()
                } else if (!graft && path === win.placePath) win.show(d)
            }
            onPlacesChanged: {
                const p = places.find(x => x.path === win.placePath)
                if (p) win.place = p
            }
        }

        // Into a folder, or a file's place in Files. A folder whose detail the place's scan folded away is scanned again
        // on its own (a closer look), and what it finds is grafted into the tree.
        function enter(i) {
            const r = rows[i]
            if (!r || r.k === "o") return
            if (r.k !== "d") { showInFiles(i); return }
            trail = trail.concat([r])
            ahead = ahead[0] === r ? ahead.slice(1) : []
            current = 0; hot = -1
            const fold = (r.c || []).find(k => k.k === "o")
            if (fold && fold.i > 1 && fold.s >= r.s * closerShare && r.s >= closerMin && !r.looked && !scanner.busy) {
                graftNode = r
                scanner.scan(pathAt(trail.length - 1), true, r.s)
            }
        }
        function goTo(d) {
            if (d < 0 || d >= trail.length - 1) return
            if (scanner.graft) scanner.cancel()
            const child = trail[d + 1]
            ahead = trail.slice(d + 1).concat(ahead)
            trail = trail.slice(0, d + 1)
            current = Math.max(0, rows.indexOf(child)); hot = -1
            folder.listView.positionViewAtIndex(current, ListView.Contain)
        }
        function up() { goTo(trail.length - 2) }
        // Down again into the folder you came up from, as long as it is still in this one (not moved to the Trash)
        function forward() {
            const i = ahead.length ? rows.indexOf(ahead[0]) : -1
            if (i < 0) { ahead = []; return }
            enter(i)
            folder.listView.positionViewAtIndex(current, ListView.Contain)
        }
        // The row the pointer last moved onto, else on from the one picked (AppLook.stepFrom, #4155)
        function move(d) {
            if (!rows.length) return
            current = Math.max(0, Math.min(rows.length - 1, c.stepFrom(folder.listView, current, d)))
            folder.listView.positionViewAtIndex(current, ListView.Contain)
        }

        // Files: the entry selected in its folder (the file manager's ShowItems), or the folder opened
        function showInFiles(i) {
            const p = pathOf(i), dir = i < 0 || !rows[i] || rows[i].k === "o"
            if (dir) { Quickshell.execDetached(scanner.argv(["xdg-open", p])); return }
            Quickshell.execDetached(scanner.argv(["sh", "-c", 'gdbus call --session --dest org.freedesktop.FileManager1 --object-path /org/freedesktop/FileManager1 '
                + '--method org.freedesktop.FileManager1.ShowItems "[\'$1\']" "" >/dev/null 2>&1 || xdg-open "$2"',
                "_", Fmt.fileUrl(p), pathAt(trail.length - 1)]))
        }
        function copyPath(i) { Quickshell.execDetached(scanner.argv(["wl-copy", pathOf(i)])); say("Copied: " + pathOf(i)) }

        // Delete: an entry to the Trash, after asking. The tree loses it at once (its folders get smaller), and Clean up
        // has it in the Trash's size.
        function trashItem(i) {
            const r = rows[i]
            if (!r || r.k === "o" || scanning) return
            // The folders it is in, as now: the user may be elsewhere, or the place scanned again, once it has gone
            const node = here, path = pathOf(i), within = trail.slice()
            confirm.ask("Move " + r.n + " to the Trash?",
                        "It takes " + Fmt.bytes(r.s) + ". The space comes free once the Trash is emptied (Clean up), and until then it can come back from the Trash in Files.",
                        () => {
                            trashProc.node = node; trashProc.item = r; trashProc.within = within
                            trashProc.command = scanner.argv(["gio", "trash", "--", path])
                            trashProc.running = true
                        })
        }
        Process {
            id: trashProc
            property var node: null
            property var item: null
            property var within: []
            stderr: StdioCollector { id: trashErr }
            onExited: code => {
                if (code !== 0) { win.say(trashErr.text.trim() || "It couldn't be moved to the Trash", true); return }
                const r = item, at = node.c.indexOf(r)
                if (at >= 0) node.c.splice(at, 1)
                // The folders it was in are that much smaller, up to the place
                for (const n of within) { n.s -= r.s; n.i -= r.k === "d" ? r.i : 1 }
                win.changed()
                win.current = Math.max(0, Math.min(win.current, win.rows.length - 1))
                win.say("Moved to the Trash: " + r.n)
                cleanPanel.refresh()
            }
        }

        // Choose a folder (⌘O): the file manager's dialog, as Mail's attachments (zenity)
        Process {
            id: chooser
            command: ["zenity", "--file-selection", "--directory", "--title=Choose a folder", "--filename=" + Quickshell.env("HOME") + "/"]
            stdout: StdioCollector { onStreamFinished: { const p = text.trim(); if (p) win.openPath(p) } }
        }
        function chooseFolder() { chooser.running = true }
        function cleanUp() { cleanPanel.open() }

        IpcHandler {
            target: "diskusage"
            // `disk-usage PATH`
            function open(path: string): void { win.openPath(path) }
            function rescan(): void { win.rescan() }
            function cleanUp(): void { win.cleanUp() }
        }

        Shortcut { sequences: ["Ctrl+R", "Meta+R"]; onActivated: win.rescan() }
        Shortcut { sequences: ["Ctrl+O", "Meta+O"]; onActivated: win.chooseFolder() }
        Shortcut { sequences: ["Ctrl+Shift+Backspace", "Meta+Shift+Backspace"]; onActivated: win.cleanUp() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.sidebarChoice = !win.sidebarShown }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

        // The sidebar's keys (#4129): Tab, and h ← at the top of a scan, go there, j k walk its rows (the places, then Choose a
        // folder and Clean up) without opening them, as a place may not be scanned yet; l o ⏎ → open the one picked,
        // h ← Esc Tab come back as it was
        property string pane: "list"
        property int sideIndex: 0
        onSidebarShownChanged: if (!sidebarShown) pane = "list"
        function toSide() {
            if (!sidebarShown) return
            sideIndex = Math.max(0, scanner.places.findIndex(p => p.path === placePath)); pane = "side"
            c.keyboard = true                  // the picked row's frame, as Tab's: the kit's moved() frames only arrows, j k
        }
        function sideMove(d) { sideIndex = Math.max(0, Math.min(scanner.places.length + 1, sideIndex + d)) }
        function sideOpen() {
            const i = sideIndex, n = scanner.places.length
            pane = "list"
            if (i < n) pickPlace(i); else if (i === n) chooseFolder(); else cleanUp()
        }
        // g starts a pair, as in every Nightdrive app: gg the first row (⇧G the last)
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }

        // The list's keys (KeySheet below lists them)
        function pressed(e) {
            const k = e.key, t = e.text, ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
            c.moved(e)                         // the arrows show the keys' frame (AppPointer)
            if (sheet.shown && k !== Qt.Key_Question) { sheet.pressed(e); e.accepted = true; return }
            const side = pane === "side"
            if (gPending && !ctrl) {
                gPending = false; gTimer.stop()
                if (t === "g") { side ? sideMove(-99) : move(-rows.length); e.accepted = true; return }
            }
            if (ctrl && k === Qt.Key_Down) stepPlace(1)
            else if (ctrl && k === Qt.Key_Up) stepPlace(-1)
            else if (ctrl && k === Qt.Key_C) copyPath(current)
            // ⌘⌫ (Meta+Backspace from keyd or Hyprland, #4806): the picked entry to the Trash, as Delete, after asking
            else if (ctrl && k === Qt.Key_Backspace && !(e.modifiers & Qt.ShiftModifier) && !side) trashItem(current)
            else if (ctrl) return
            else if (t === "g") { gPending = true; gTimer.restart() }
            else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { if (side) pane = "list"; else toSide() }
            else if (k >= Qt.Key_1 && k <= Qt.Key_9) { pane = "list"; pickPlace(k - Qt.Key_1) }
            else if (side) {
                if (k === Qt.Key_Down || k === Qt.Key_J) sideMove(1)
                else if (k === Qt.Key_Up || k === Qt.Key_K) sideMove(-1)
                else if (k === Qt.Key_Home) sideMove(-99)
                else if (k === Qt.Key_End || t === "G") sideMove(99)
                else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_O) sideOpen()
                else if (k === Qt.Key_Left || k === Qt.Key_H || k === Qt.Key_Escape) pane = "list"
                else { sheet.pressed(e); return }
            }
            else if (k === Qt.Key_Down || k === Qt.Key_J) move(1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) move(-1)
            else if (k === Qt.Key_PageDown) move(10)
            else if (k === Qt.Key_PageUp) move(-10)
            else if (k === Qt.Key_Home) move(-rows.length)
            else if (k === Qt.Key_End || t === "G") move(rows.length)
            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || k === Qt.Key_L) enter(current)
            else if ((k === Qt.Key_Left || k === Qt.Key_H) && trail.length <= 1) toSide()
            else if (k === Qt.Key_Left || k === Qt.Key_H || k === Qt.Key_Backspace) up()
            else if (k === Qt.Key_Escape) { if (scanning) stopScan(); else up() }
            else if (k === Qt.Key_O) showInFiles(current)
            else if (k === Qt.Key_C) copyPath(current)
            else if (k === Qt.Key_Delete || t === "d") trashItem(current)       // asks first
            else { sheet.pressed(e); return }
            e.accepted = true
        }

        // A narrow window hides the sidebar (⌘B shows it all the same)
        readonly property int sidebarMin: 760
        property var sidebarChoice: null
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= sidebarMin

        Component.onCompleted: {
            openPlace({ name: "Home", path: Quickshell.env("HOME"), glyph: "house" })
            cleanPanel.refresh()
            folder.list.forceActiveFocus()
        }

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            PlaceList {
                Layout.preferredWidth: win.width < 900 ? 190 : 220
                visible: win.sidebarShown
                c: win.look
                headerHeight: 58
                // The logo as Tasks', Calendar's and Contacts' (#3977): 19 px, its top 2 px over the page's line, the rows as there
                titleSize: 19
                titleY: c.top - (c.compact ? 0 : 2) - 2
                FontMetrics { id: name17; font.family: win.look.mono; font.pixelSize: 17; font.weight: Font.Bold }
                contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
                bottomMargin: 18
                places: scanner.places
                current: win.placePath
                keyed: win.pane === "side"
                keyIndex: win.sideIndex
                cleanable: cleanPanel.total
                onPicked: index => { win.pane = "list"; win.pickPlace(index); folder.list.forceActiveFocus() }
                onChoose: win.chooseFolder()
                onCleanUp: win.cleanUp()
            }
            FolderView {
                id: folder
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                app: win
            }
        }

        CleanPanel {
            id: cleanPanel
            behind: content
            c: win.look
            onCleaned: freed => win.say("Freed " + Fmt.bytes(freed) + ". ⌘R scans " + win.placeName + " again.")
            onClosed: folder.list.forceActiveFocus()
        }
        // The kit's question before Delete; ask() keeps what a yes does until the answer
        AppConfirm {
            id: confirm
            behind: content
            c: win.look
            visible: false
            action: "Move to Trash"
            property var onYes: null
            function ask(q, d, yes) { question = q; detail = d; onYes = yes; visible = true }
            onAnswered: ok => {
                visible = false
                const f = onYes
                onYes = null
                folder.list.forceActiveFocus()
                if (ok && f) f()
            }
        }

        AppToast { id: toast; c: win.look; z: 10 }
        // The mouse's back button goes up a folder as ← does, forward down again (#4947)
        AppMouseNav {
            id: mouseNav
            enabled: content.enabled           // off while a panel or question is open over the window (behind: content)
            onBack: win.up()
            onForward: win.forward()
        }

        KeySheet {
            id: sheet
            c: win.look
            groups: [
                { title: "Folders", keys: [Shared.line("move"), Shared.like("open", "⏎  →  l", "Open the folder (a file: show it in Files)"), Shared.like(["back", "close"], "←  h  ⌫  Esc", "Up a folder (h ← at the top: the sidebar)"),
                                          Shared.line("ends"), ["PgUp PgDn", "Ten up, down"], Shared.like("open", "o", "Show in Files"), Shared.line("copy", "Copy the path"), Shared.line("delete", "Move to the Trash (asks first)")] },
                { title: "Window", keys: [Shared.line("views", "A place in the sidebar"), Shared.like(["move", "open", "back", "close"], "j k  l o ⏎  h Esc {sidebar}", "Move, open it, back to the list"), Shared.line("panes", "Sidebar, list"), Shared.line("stepView", "Previous, next place"), ["⌘O", "Choose a folder"], Shared.line("reload", "Scan again"),
                                         Shared.line("close", "Stop a scan"), ["⌘⇧⌫", "Clean up"], Shared.line("sidebar", "Hide or show the sidebar"), Shared.line("help"), Shared.line("quit")] }
            ]
        }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
