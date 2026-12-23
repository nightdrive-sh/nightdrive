import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Logs (#4425, #3286's plan): the journal, log files and the signal bus in one window. The sources in the sidebar
// (SourceSidebar), the open one's entries followed live (EntryList, EntryRow), filtered by level and words (FilterBar),
// all kept by Store, which reads them from bin/logs (lib/cli.py). This file holds the window together: the IPC
// (`logs open SOURCE --at TIME`), what the keys do (kit/AppKeys; their sheet: KeyHelp.qml), copy and Claude: the marked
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

        // → l o ⏎ with no entry picked step into the list: while following, the newest (where the eye is), else the top one
        // in sight; it stops following, as j k do, so the entry stays put while more come (#4435)
        function showPicked() {
            if (store.index >= 0 || !store.shown.count) return
            win.look.keyboard = true
            if (store.following) { store.following = false; store.pick(store.shown.count - 1) }
            else store.pick(win.look.topRow(list.view))
        }
        function find() {
            keys.navOpen = false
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
                keys.toList()
            }
            function reload(): void { store.reload() }
        }
        Timer {
            id: atWait
            property string time: ""
            interval: 300; repeat: true; running: time !== ""
            onTriggered: if (!store.loading) { store.at(time); time = "" }
        }
        Shortcut { sequence: "F5"; onActivated: store.reload() }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "logs"
                c: win.look
                sheet: sheet; sidebar: nav; list: list; view: list.view; goTo: sourceJump
                navCount: nav.rows.length; navIndex: nav.current
                onNavPicked: i => nav.openAt(i)
                count: store.shown.count; index: store.index
                onPicked: i => { store.following = false; store.pick(i) }
                // From the sidebar's keys the entries come with one picked, as the other apps' lists (#4435)
                enter: () => win.showPicked()
                marking: ({ count: store.markCount, rows: () => store.chosen(), toggle: i => store.toggleMark(i), set: (i, on) => store.setMark(i, on),
                            all: () => store.markAll(), clear: () => store.clearMarks() })
                does: ({
                    move: d => win.step(d),
                    ends: last => last ? win.last() : win.first(),
                    open: () => store.index < 0 ? win.showPicked() : store.toggle(store.index),
                    // With none picked s marks the newest, as c takes it
                    select: t => { if (t === "s" && store.index < 0) { store.following = false; store.pick(store.shown.count - 1) } return keys.pass },
                    search: () => win.find(),
                    close: () => win.letGo(),
                    copy: () => win.copy(),
                    "new": () => win.addFile(),
                    "delete": () => win.removeFile(store.current),      // the open log out of the sidebar, never an entry
                    undo: () => toast.act(),
                    reload: () => store.reload()
                })
                navDoes: ({ "delete": () => win.removeFile(store.current) })
                own: ({
                    e: () => list.filter.next(),
                    f: () => store.following = !store.following,
                    "⇧C": () => win.inspect(),
                    a: () => win.toggleAlert(),
                    Menu: () => menu.atCurrent(list.view), "⇧F10": () => menu.atCurrent(list.view),
                    Space: () => win.scroll(list.view.height - 80), "⇧Space": () => win.scroll(80 - list.view.height),
                    PgDn: () => win.scroll(list.view.height - 80), PgUp: () => win.scroll(80 - list.view.height)
                })
                navOwn: ({ a: () => win.toggleAlert() })
            }

            SourceSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : win.width < 900 ? 200 : 240
                Layout.fillWidth: keys.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onChosen: if (keys.onePane) keys.toList()
                onAddFile: win.addFile()
                onRemoveFile: s => win.removeFile(s)
                onAlertToggled: win.toggleAlert()
            }
            EntryList {
                id: list
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                store: store
                navShown: keys.navShown
                active: activeFocus
                focus: true
                onShowNav: keys.toSidebar()
                onSearchDone: clear => win.searchDone(clear)
                onRowMenu: (row, i, pos) => menu.at(row, i, pos)
                onAlertToggled: win.toggleAlert()
            }
        }

        // Esc, a step at a time: the marks (the kit's), the open trace, the words, the picked entry
        function letGo() {
            if (store.markCount) return keys.pass
            if (store.index >= 0 && store.shown.get(store.index).open) store.toggle(store.index)
            else if (store.words) searchDone(true)
            else if (store.index >= 0) store.pick(-1)
            else return keys.pass
        }

        EntryMenu { id: menu; app: win }
        AppPrompt { id: prompt; behind: content; c: win.look; onClosed: list.forceActiveFocus() }
        SourceJump { id: sourceJump; c: win.look; nav: nav; onWent: id => { store.open(id); keys.toList() } }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppReload {}
}
