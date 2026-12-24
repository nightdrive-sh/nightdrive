import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Text, Nightdrive's editor for plain text: what opens a .txt, .csv, .json, a config file or a script that no code
// editor was chosen for (Settings › Apps › Default apps). The files open beside each other, listed in the sidebar once
// there are two; each keeps its own text, undo and place (Doc.qml). Saved on ⌘S only, never by itself (Doc.qml says why),
// and nothing unsaved is lost: closing a file or quitting asks first, and it is kept for the next time while it is
// written, a close, a crash or a reload aside (TextKeep.qml).
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true }
        title: "Text"
        implicitWidth: 860
        implicitHeight: 640
        color: c.bg
        // ⌘W closes the window before anything can ask (Quickshell can't refuse a close, nor show the window again):
        // what isn't saved is kept (TextKeep, lib/kept.py) and comes back, still unsaved, when Text opens next
        onClosed: keep.leave(true)

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as the other apps' (#5898)
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c
        readonly property string lib: Quickshell.shellDir + "/../lib"
        readonly property string script: lib + "/textfile.py"

        property var docs: []
        property int current: -1
        readonly property QtObject doc: current >= 0 && current < docs.length ? docs[current] : null
        property var sidebarChoice: null           // ⌘B's; by itself the list shows from two files up
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : docs.length > 1
        readonly property string home: Quickshell.env("HOME") || ""

        function show(i) {
            current = i
            if (doc) doc.focusText()
        }
        function step(d) { if (docs.length) show((current + d + docs.length) % docs.length) }
        function unsaved() { return docs.filter(d => d.dirty || d.gone) }
        function failed(text) { toast.show(text, { danger: true }) }

        // Open: each path in turn (one read at a time); one open already is shown instead
        property var queue: []
        property var reading: null                 // the job whose file is being read
        function waiting() { return (reading ? [reading] : []).concat(queue) }
        function open(path) { queue.push({ path: path, kept: null }); next() }
        // kept: one a reload or the last window left (TextKeep.place; with an id it came from disk), its unsaved text
        // put back over the file's
        function openKept(kept) { queue.push({ path: kept.path || "", kept: kept }); next() }
        function next() {
            while (!reading && queue.length) {
                const job = queue.shift(), kept = job.kept
                if (!job.path) { newDoc(kept); continue }
                const i = docs.findIndex(d => d.path === job.path)
                if (i >= 0) { openAlready(i, kept); continue }
                reading = job
                opener.run(["python3", script, "read", job.path], null, (code, out, err) => {
                    reading = null
                    let info = null
                    if (code === 0) try { info = JSON.parse(out) } catch (e) {}
                    if (info) add(info, kept)
                    else if (kept && typeof kept.text === "string") rescue(kept, err)
                    else failed(err)
                    next()
                })
            }
            // The one shown before a reload may not have opened
            if (!reading && current < 0 && docs.length) show(0)
        }
        function add(info, kept) {
            const d = docComp.createObject(stack, { c: c, script: script })
            d.load(info)
            if (kept) { d.restore(kept); keep.opened(d, kept) }
            put(d, kept)
            if (kept) came(d, kept)
        }
        // The file opened before its kept text came (`text FILE` right at the start): the text goes over it, unless
        // something was typed there already, when each stays, the kept one as an untitled doc
        function openAlready(i, kept) {
            const d = docs[i]
            if (!kept || typeof kept.text !== "string") { show(i); return }
            if (d.dirty && d.area.text !== kept.text) { rescue(kept, d.name + " has other changes"); return }
            d.restore(kept)
            keep.opened(d, kept)
            show(i)
            came(d, kept)
        }
        // Kept text whose file can't take it (moved, deleted, on a drive that is away): an untitled doc with its name
        function rescue(kept, why) {
            const cut = kept.path.lastIndexOf("/")
            newDoc(Object.assign({}, kept, { path: "", untitled: kept.path.slice(cut + 1), dir: kept.path.slice(0, cut) || "/",
                                             base: Qt.md5(""), rescued: true }))
            failed(why + ": what you wrote is in an untitled file")
        }
        function came(d, kept) {
            // Not dirty: it was saved, and the window killed before it forgot the draft
            if (kept.id && !kept.rescued && d.dirty) toast.show("Not saved when the window closed: " + d.name + " is as you left it")
        }
        function put(d, kept) {
            d.choosePath = win.choosePath
            d.message.connect((t, danger) => toast.show(t, { danger: danger }))
            d.edited.connect(keep.changed)
            // The last words before ⌘S too: killed as it saves, an older draft would come back over the newer file
            d.savingChanged.connect(() => { if (d.saving) keep.sync() })
            d.saved.connect(keep.sync)             // its draft goes at once, not to come back after a kill
            docs = docs.concat([d])
            // After a reload the one shown before it is shown again (shown: false for the others)
            if (!kept || kept.shown !== false) show(docs.length - 1)
        }

        // ⌘O asks the desktop's Open window (lib/pick.py: Files' picker when it is on), from the open file's folder
        function pickOpen() {
            if (picker.busy) return                // one is open already
            picker.run(["python3", lib + "/pick.py", "open", doc ? doc.dir : home], null, (code, out) => {
                if (code === 0) out.split("\n").filter(p => p).forEach(p => win.open(p))
            })
        }

        // ⌘N: an untitled doc at once, as a Mac's editor (#4310); where it goes is asked on its first save, from the
        // folder of the file open before. kept: an untitled one the closed window kept ({untitled, dir, text}).
        function newDoc(kept) {
            const d = docComp.createObject(stack, { c: c, script: script })
            d.startUntitled(untitledName(kept ? kept.untitled : "Untitled"), kept ? kept.dir || home : doc ? doc.dir : home)
            if (kept) { d.restore(kept); keep.opened(d, kept) }
            put(d, kept)
            if (kept) came(d, kept)
        }
        // "Untitled", then "Untitled 2" … : the first name no open untitled doc has (kept.py knows them by it)
        function untitledName(name) {
            const taken = docs.filter(d => d.untitled).map(d => d.name)
            let n = 1
            while (taken.includes(n === 1 ? name : name + " " + n)) n++
            return n === 1 ? name : name + " " + n
        }
        // An untitled doc's Save picker (Doc.saveAs): one at a time, so quitting with several asks for each in turn,
        // the doc shown while its picker is up. then(path), "" when cancelled.
        property var picks: []
        function choosePath(d, then) { picks.push({ doc: d, then: then }); nextPick() }
        function nextPick() {
            if (saver.busy || !picks.length) return
            const job = picks.shift()
            const i = docs.indexOf(job.doc)
            if (i < 0) { job.then(""); nextPick(); return }
            show(i)
            saver.run(["python3", lib + "/pick.py", "save", job.doc.saveName, job.doc.dir || home], null,
                      (code, out) => job.then(code === 0 ? out.split("\n")[0] : ""))
        }

        // Close a file: asked first when it isn't saved (Save, Don't save, Cancel)
        function close(d) {
            if (!d) return
            if (d.dirty || d.gone) ask("Save the changes to " + d.name + "?", "", ok => {
                if (ok) d.save(saved => { if (saved && !d.dirty) win.drop(d) })      // typed in meanwhile: stays
                else win.drop(d)
            })
            else drop(d)
        }
        function drop(d) {
            const i = docs.indexOf(d)
            docs = docs.filter(x => x !== d)
            keep.sync()                            // saved or thrown away: its draft goes
            d.destroy()
            if (current >= docs.length || i < current) current = Math.max(-1, current - 1)
            show(Math.max(docs.length ? 0 : -1, current))
        }

        // Quit (⌘Q through quit-commands, or the window closed): asked first when anything isn't saved; Save writes
        // each file and quits once all are written (one that can't be stays open, saying why)
        function quit() {
            const left = unsaved()
            if (!left.length) { keep.leave(false); return }
            ask(left.length === 1 ? "Save the changes to " + left[0].name + "?" : "Save the changes to " + left.length + " files?",
                left.length === 1 ? "" : left.map(d => d.name).join(", "), ok => {
                if (!ok) { keep.leave(false); return }
                let waiting = left.length, all = true
                left.forEach(d => d.save(saved => { all = all && saved; if (--waiting === 0 && all && !unsaved().length) keep.leave(false) }))
            })
        }

        // The question: then(true) Save, then(false) Don't save; Cancel does nothing
        property var answer: null
        function ask(question, detail, then) {
            confirm.question = question; confirm.detail = detail; answer = then
            confirm.visible = true
        }
        function answered(how) {
            const then = answer
            answer = null
            confirm.visible = false
            if (doc) doc.focusText()
            if (then && how !== null) then(how)
        }

        function find(back) { if (finder.open) finder.next(back); else finder.show() }

        Run { id: opener }
        Run { id: picker }
        Run { id: saver; onBusyChanged: win.nextPick() }
        Component { id: docComp; Doc {} }

        IpcHandler {
            target: "text"
            function open(path: string): void { win.open(path) }
            function quit(): void { win.quit() }
            function leave(): void { keep.leave(true) }     // `text quit`, `text restart`: unasked, what isn't saved kept
        }

        // The app's own; the shared ones are in AppKeys below
        Shortcut { sequences: ["Ctrl+S", "Meta+S"]; enabled: !!win.doc && !confirm.visible; onActivated: win.doc.conflicted ? win.doc.keepMine() : win.doc.save() }
        Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: !confirm.visible; onActivated: win.pickOpen() }
        Shortcut { sequences: ["Ctrl+Shift+W", "Meta+Shift+W"]; enabled: !confirm.visible; onActivated: win.close(win.doc) }
        Shortcut { sequences: ["Ctrl+G", "Meta+G"]; enabled: !!win.doc && !confirm.visible; onActivated: win.find(false) }
        Shortcut { sequences: ["Ctrl+Shift+G", "Meta+Shift+G"]; enabled: !!win.doc && !confirm.visible; onActivated: win.find(true) }
        Shortcut { sequences: ["Ctrl+Tab"]; onActivated: win.step(1) }
        Shortcut { sequences: ["Ctrl+Shift+Tab", "Ctrl+Backtab"]; onActivated: win.step(-1) }
        Shortcut { sequences: ["Ctrl+?", "Ctrl+Shift+/"]; onActivated: sheet.shown = !sheet.shown }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            AppSidebar {
                id: side
                visible: win.sidebarShown
                Layout.preferredWidth: 220
                c: win.look
                title: "Text"
                spacing: 2
                Repeater {
                    model: win.docs
                    AppNavRow {
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        c: win.look
                        glyph: "file-text"
                        label: modelData.name
                        count: modelData.dirty || modelData.gone ? "•" : ""
                        countColor: win.look.primary
                        selected: index === win.current
                        onClicked: win.show(index)
                    }
                }
                Item { Layout.fillHeight: true }    // the rows at the top
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0
                DocBar {
                    Layout.fillWidth: true
                    c: win.look
                    doc: win.doc
                    onOpen: win.pickOpen()
                    onNewFile: win.newDoc()
                    onSave: win.doc.save()
                    onKeepMine: win.doc.keepMine()
                    onKeepTheirs: win.doc.keepTheirs()
                    onClose: win.close(win.doc)
                }
                FindBar {
                    id: finder
                    Layout.fillWidth: true
                    c: win.look
                    doc: win.doc
                    onClosed: if (win.doc) win.doc.focusText()
                }
                Item {
                    id: stack
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    // Only the file shown is visible; the others keep their state behind it
                    onChildrenChanged: win.currentChanged()
                    Connections {
                        target: win
                        function onCurrentChanged() {
                            for (const d of win.docs) { d.anchors.fill = stack; d.visible = d === win.doc }
                        }
                        function onDocsChanged() { win.currentChanged() }
                    }
                    // With no file open nothing takes the keys (a doc's text area does otherwise): the start screen
                    // takes them, so the shared n makes a new file as its New button does (#5006). AppKeys is in it, not
                    // beside AppPointer as in the other apps: in a file every plain key is the text's, in one only to
                    // read too, where n would otherwise come through. Its ⌘ keys work in a file as well.
                    Item {
                        id: startKeys
                        focus: !win.doc
                        AppKeys {
                            app: "text"
                            c: win.look
                            sheet: sheet; list: startKeys
                            sheetTakes: false       // the text is written in with the sheet up, so its ⌘ keys work too
                            marks: false
                            does: ({
                                "new": () => win.newDoc(),
                                search: () => { if (win.doc) finder.show() },
                                sidebar: () => win.sidebarChoice = !win.sidebarShown,
                                quit: () => win.quit()
                            })
                            own: ({ "⇧N": () => win.newDoc() })      // as n: the start screen has nothing else for it
                        }
                        // Back to it once the last file closes (the closed doc had the focus)
                        Connections {
                            target: win
                            function onDocChanged() { if (!win.doc) startKeys.forceActiveFocus() }
                        }
                        Component.onCompleted: if (!win.doc) forceActiveFocus()
                    }
                    Column {
                        anchors.centerIn: parent
                        visible: !win.doc
                        spacing: 14
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: "Open a file from Files, or here"
                            color: win.look.dim; font.family: win.look.font; font.pixelSize: Theme.size.text
                        }
                        Row {
                            anchors.horizontalCenter: parent.horizontalCenter
                            spacing: 8
                            AppButton { c: win.look; large: true; glyph: "folder-open"; label: "Open"; onClicked: win.pickOpen() }
                            AppButton { c: win.look; large: true; glyph: "file-plus"; label: "New"; onClicked: win.newDoc() }
                        }
                    }
                }
            }
        }

        AppConfirm {
            id: confirm
            behind: content
            c: win.look
            visible: false
            action: "Save"
            glyph: "save"
            other: "Don't save"
            onAnswered: ok => win.answered(ok ? true : null)
            onOtherChosen: win.answered(false)
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload { onReloading: keep.now() }
    TextKeep { id: keep; win: win }
}
