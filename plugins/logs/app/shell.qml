import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Logs (#4425, #3286's plan): the journal, log files and the signal bus in one window. The sources in the sidebar
// (SourceSidebar), the open one's entries followed live (EntryList, EntryRow), filtered by level and words (FilterBar),
// all kept by Store, which reads them from bin/logs (lib/cli.py). This file holds the window together: the narrow
// window's turns, the IPC (`logs open SOURCE --at TIME`), the keys (their sheet: KeyHelp.qml), copy and Claude: the marked
// rows (s, ⇧↑ ⇧↓, ⇧-click) or else the picked one go to Ask Claude or a session (bin/logs ask, masked there), and a
// right click offers it all (EntryMenu).
ShellRoot {
    id: shell
    // Where it was, over a reload on save (kit/AppKeep): the source, the filter and the sidebar's folds
    AppKeep {
        name: "logs"
        state: ({ source: store.source, level: store.level, words: store.words,
                  ownOpen: nav.ownOpen, unitsOpen: nav.unitsOpen })
        onLoaded: kept => {
            if (!kept) return
            nav.ownOpen = kept.ownOpen !== false; nav.unitsOpen = !!kept.unitsOpen
            store.level = kept.level || "debug"; store.words = kept.words || ""
            list.filter.field.text = store.words
            if (kept.source) store.open(kept.source)
        }
    }
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Logs"
        implicitWidth: 1200
        implicitHeight: 760
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }
        Store { id: store }
        AppCli { id: ask; command: [store.logs] }
        readonly property QtObject logStore: store
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        // Below onePaneMax the sidebar and the entries take turns (Tab, h or the header's button show the sources, a
        // pick the entries again); wider, ⌘B hides the sidebar
        readonly property int onePaneMax: 720
        readonly property bool onePane: width < onePaneMax
        property bool navOpen: false
        property bool sidebarChoice: true
        readonly property bool navShown: onePane ? navOpen : sidebarChoice
        onOnePaneChanged: navOpen = false
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }

        function toSources() {
            if (onePane) navOpen = true; else sidebarChoice = true
            nav.forceActiveFocus()
        }
        // From the sidebar's keys (l ⏎ → Esc Tab) the entries come with one picked, as the other apps' lists (#4435)
        function fromSources(keys) { navOpen = false; list.forceActiveFocus(); if (keys) showPicked() }
        // → l o ⏎ with no entry picked step into the list: while following, the newest (where the eye is), else the top one
        // in sight; it stops following, as j k do, so the entry stays put while more come (#4435)
        function showPicked() {
            if (store.index >= 0 || !store.shown.count) return
            win.look.keyboard = true
            if (store.following) { store.following = false; store.pick(store.shown.count - 1) }
            else store.pick(win.look.topRow(list.view))
        }
        function find() {
            if (onePane) navOpen = false
            list.filter.field.forceActiveFocus()
        }
        function searchDone(clear) {
            if (clear) { list.filter.field.text = ""; store.words = "" }
            list.forceActiveFocus()
        }
        // The marked entries, else the picked one, else the newest in sight (Store.chosen)
        // The text goes to wl-copy's stdin: as an argument, one over 128 KiB (⌘A c) failed and nothing was copied, and
        // the toast said it was (#4804). It speaks once wl-copy has taken it.
        function copy() {
            const rows = store.chosen()
            const t = rows.map(i => store.text(i)).filter(t => t).join("\n")
            if (!t) return
            copier.createObject(win, { input: t, done: rows.length > 1 ? "Copied " + rows.length + " entries"
                : "Copied the entry" + (store.entry(rows[0]).trace ? " with its trace" : "") })
        }
        Component {
            id: copier
            Process {
                property string input
                property string done
                running: true
                stdinEnabled: true
                command: ["wl-copy"]
                stderr: StdioCollector { id: copyErr }
                onStarted: { write(input); input = ""; stdinEnabled = false }   // the end of stdin is the end of the text
                onExited: code => {
                    if (code === 0) toast.show(done)
                    else toast.show("Couldn't copy: " + (copyErr.text.trim().split("\n").pop() || "wl-copy failed"),
                                    { danger: true })
                    destroy()
                }
            }
        }
        // What goes to Claude: the entries as Store has them, for bin/logs ask (lib/ask.py) to slim and mask
        function request() {
            const entries = store.chosen().map(i => store.entry(i)).filter(e => e)
            return entries.length ? JSON.stringify({ source: store.source, title: list.title(), entries: entries }) : ""
        }
        // ⇧C, Inspect with Claude: a request to Ask Claude at once (explain these, need I do something), its answer in
        // Ask Claude's toast
        function inspect() {
            const req = request()
            if (!req) return
            const n = store.chosen().length
            ask.run(["ask", "inspect"], (d, err) => {
                if (err) return toast.show(err, { danger: true })
                toast.show(d && d.state === "busy" ? "Claude is busy: the request waits in Ask Claude"
                           : d && d.to === "notification" ? "Asked Claude: the answer comes as a notification"
                           : "Asked Claude about " + (n > 1 ? n + " entries" : "the entry"))
            }, req)
        }
        // s marks or unmarks the row and goes on to the next; ⇧↓ ⇧↑ mark on the way, both ends (the kit's select)
        function mark() {
            if (store.index < 0) { store.following = false; store.pick(store.shown.count - 1) }
            if (store.index < 0) return
            store.toggleMark(store.index)
            step(1)
        }
        function markMove(d) {
            if (store.index < 0) return step(d)
            store.setMark(store.index, true)
            step(d)
            store.setMark(store.index, true)
        }
        function step(d) {
            store.following = false
            const from = store.index >= 0 ? store.index : d > 0 ? -1 : store.shown.count
            store.pick(c.stepFrom(list.view, from, d))
        }
        function first() { store.following = false; store.pick(0) }
        function last() { store.pick(-1); store.following = true }
        function scroll(d) {
            const v = list.view
            v.contentY = Math.max(v.originY, Math.min(v.contentY + d, v.originY + v.contentHeight - v.height))
            store.following = v.atYEnd
        }

        // n: a log file of one's own, by its path or a glob, or another computer's (ssh:HOST…); d takes one out, ⌘Z
        // puts it back
        function addFile() {
            prompt.ask("Add a log", "", text => store.addFile(text, (ok, out) => {
                if (!ok) return toast.show(out || "Couldn't add it", { danger: true })
                toast.show(out)
                const kept = out.replace(/^(Added|Already there): /, "")
                Qt.callLater(() => store.open(kept.startsWith("ssh:") ? kept : "file:" + kept))
            }), -1, "A file or a glob (~/Projects/app/logs/*.log reads its newest), or ssh:HOST for a server's journal, ssh:HOST:file:/var/log/app.log")
        }
        // a: the open source's errors as log.error signals (a notification by default, rules may act on them)
        function toggleAlert() {
            const s = store.current
            if (!s || s.kind === "signals") return toast.show("Signals can't send log.error: a rule's error would fire it again")
            const on = !s.alert
            store.setAlert(on, (ok, out) => {
                if (!ok) return toast.show(out || "Couldn't change it", { danger: true })
                toast.show(on ? "Its errors now send log.error: a notification, or your rules" : "No longer sends log.error")
            })
        }
        function removeFile(s) {
            if (!s || !s.added)
                return toast.show(s && s.kind === "file" ? "Found by itself: it can't be taken out" : "Only a log you added can be taken out")
            const path = s.added
            store.removeFile(path, (ok, out) => {
                if (!ok) return toast.show(out, { danger: true })
                toast.show("Took out " + path, { action: "Undo", run: () => store.addFile(path, () => {}) })
                if (store.source === s.id) store.open("journal:user")
            })
        }

        IpcHandler {
            target: "logs"
            // `logs open SOURCE [--at TIME]`: that source, at that time once its entries are in
            function openSource(source: string, at: string): void {
                store.open(source)
                if (at) atWait.time = at
                win.fromSources()
            }
            function reload(): void { store.reload() }
        }
        Timer {
            id: atWait
            property string time: ""
            interval: 300; repeat: true; running: time !== ""
            onTriggered: if (!store.loading) { store.at(time); time = "" }
        }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.onePane ? (win.navOpen ? win.fromSources() : win.toSources()) : win.sidebarChoice = !win.sidebarChoice }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
        Shortcut { sequences: ["Ctrl+F", "Meta+F"]; enabled: !prompt.visible; onActivated: win.find() }
        Shortcut { sequences: ["Ctrl+R", "Meta+R", "F5"]; onActivated: store.reload() }
        Shortcut { sequences: ["Ctrl+Z", "Meta+Z"]; enabled: !list.filter.field.activeFocus; onActivated: toast.act() }
        Shortcut { sequences: ["Ctrl+C", "Meta+C"]; enabled: list.activeFocus; onActivated: win.copy() }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; enabled: !prompt.visible; onActivated: win.addFile() }
        Shortcut { sequences: ["Ctrl+A", "Meta+A"]; enabled: list.activeFocus; onActivated: store.markAll() }
        Shortcut { sequences: ["Menu", "Shift+F10"]; enabled: list.activeFocus; onActivated: menu.atCurrent(list.view) }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            Keys.onPressed: e => win.anywhere(e)

            SourceSidebar {
                id: nav
                visible: win.navShown
                Layout.preferredWidth: win.onePane ? -1 : win.width < 900 ? 200 : 240
                Layout.fillWidth: win.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onDone: win.fromSources(true)
                onChosen: if (win.onePane) win.fromSources()
                onAddFile: win.addFile()
                onRemoveFile: s => win.removeFile(s)
                onAlertToggled: win.toggleAlert()
            }
            EntryList {
                id: list
                visible: !(win.onePane && win.navOpen)
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                store: store
                navShown: win.navShown
                active: activeFocus
                focus: true
                onShowNav: win.toSources()
                onSearchDone: clear => win.searchDone(clear)
                onRowMenu: (row, i, pos) => menu.at(row, i, pos)
                onAlertToggled: win.toggleAlert()
                Keys.onPressed: e => win.key(e)
            }
        }

        // What the sidebar leaves alone, as the entries have it
        function anywhere(e) {
            sheet.pressed(e)
            if (e.accepted || e.text !== "/") return
            win.find()
            e.accepted = true
        }
        function key(e) {
            const k = e.key, shift = e.modifiers & Qt.ShiftModifier
            const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
            const enter = k === Qt.Key_Return || k === Qt.Key_Enter
            win.look.moved(e)
            sheet.pressed(e)
            if (e.accepted) return
            if (cmd) {
                if (k === Qt.Key_Down || k === Qt.Key_Up) nav.stepView(k === Qt.Key_Down ? 1 : -1)
                else if (k === Qt.Key_Backspace) { if (!e.isAutoRepeat) win.removeFile(store.current) }
                else return
                e.accepted = true
                return
            }
            const gg = win.gPending && e.text === "g"
            win.gPending = false
            if (shift && (k === Qt.Key_Down || k === Qt.Key_Up)) win.markMove(k === Qt.Key_Down ? 1 : -1)
            else if (k === Qt.Key_Down || k === Qt.Key_J) win.step(1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) win.step(-1)
            else if (k === Qt.Key_Home || gg) win.first()
            else if (e.text === "g") { win.gPending = true; gTimer.restart() }
            else if (k === Qt.Key_End || e.text === "G") win.last()
            else if (enter || e.text === "o" || e.text === "l" || k === Qt.Key_Right) store.index < 0 ? win.showPicked() : store.toggle(store.index)
            else if (e.text === "h" || k === Qt.Key_Left || k === Qt.Key_Tab || k === Qt.Key_Backtab) { win.look.keyboard = true; win.toSources() }
            else if (k >= Qt.Key_1 && k <= Qt.Key_9) nav.openAt(k - Qt.Key_1)
            else if (e.text === "/") win.find()
            else if (e.text === "e") list.filter.next()
            else if (e.text === "f") store.following = !store.following
            else if (e.text === "c") win.copy()
            else if (e.text === "C") win.inspect()
            else if (e.text === "s") win.mark()
            else if (e.text === "n") win.addFile()
            else if (e.text === "a") win.toggleAlert()
            else if (e.text === "d" || k === Qt.Key_Delete) win.removeFile(store.current)
            else if (k === Qt.Key_Space) win.scroll((shift ? -1 : 1) * (list.view.height - 80))
            else if (k === Qt.Key_PageDown) win.scroll(list.view.height - 80)
            else if (k === Qt.Key_PageUp) win.scroll(-(list.view.height - 80))
            else if (k === Qt.Key_Escape) {
                if (store.markCount) store.clearMarks()
                else if (store.index >= 0 && store.shown.get(store.index).open) store.toggle(store.index)
                else if (store.words) win.searchDone(true)
                else if (store.index >= 0) store.pick(-1)
                else return
            }
            else return
            e.accepted = true
        }

        EntryMenu { id: menu; app: win }
        AppPrompt { id: prompt; behind: content; c: win.look; onClosed: list.forceActiveFocus() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppReload {}
}
