import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Logs (#4425, #3286's plan): the journal, log files and the signal bus in one window. The sources in the sidebar
// (SourceSidebar), the open one's entries followed live (EntryList, EntryRow), filtered by level and words (FilterBar),
// all kept by Store, which reads them from bin/logs (lib/cli.py). This file holds the window together: the narrow
// window's turns, the IPC (`logs open SOURCE --at TIME`), the keys (their sheet: KeyHelp.qml), copy and send to Claude.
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
        function fromSources() { navOpen = false; list.forceActiveFocus() }
        function find() {
            if (onePane) navOpen = false
            list.filter.field.forceActiveFocus()
        }
        function searchDone(clear) {
            if (clear) { list.filter.field.text = ""; store.words = "" }
            list.forceActiveFocus()
        }
        // The picked entry, else the newest in sight
        function target() { return store.index >= 0 ? store.index : store.shown.count - 1 }
        function copy() {
            const t = store.text(target())
            if (!t) return
            Quickshell.execDetached(["wl-copy", "--", t])
            toast.show("Copied the entry" + (store.entry(target()).trace ? " with its trace" : ""))
        }
        // As ⌘⌃C: the entry goes to the clipboard, then the launcher's Send to Claude offers it to a session, where it
        // waits at the prompt for the question (config/hypr/scripts/send-capture, claude-send-paste)
        function toClaude() {
            const t = store.text(target())
            if (!t) return
            Quickshell.execDetached(["sh", "-c", 'printf %s "$1" | wl-copy && exec "$HOME/.config/hypr/scripts/send-capture" sendclaude',
                                     "sh", t])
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

        // n: a log file of one's own, by its path or a glob; d takes one out, ⌘Z puts it back
        function addFile() {
            prompt.ask("Add a log file", "", text => store.addFile(text, (ok, out) => {
                if (!ok) return toast.show(out || "Couldn't add it", { danger: true })
                toast.show(out)
                Qt.callLater(() => store.open("file:" + out.replace(/^(Added|Already there): /, "")))
            }), -1, "A path, or a glob: ~/Projects/app/logs/*.log reads its newest file")
        }
        function removeFile(s) {
            if (!s || s.kind !== "file" || !s.added)
                return toast.show(s && s.kind === "file" ? "Found by itself: it can't be taken out" : "Only a file you added can be taken out")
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

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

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
                onDone: win.fromSources()
                onChosen: if (win.onePane) win.fromSources()
                onAddFile: win.addFile()
                onRemoveFile: s => win.removeFile(s)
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
                Keys.onPressed: e => win.key(e)
            }
        }

        function key(e) {
            const k = e.key, shift = e.modifiers & Qt.ShiftModifier
            const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
            const enter = k === Qt.Key_Return || k === Qt.Key_Enter
            win.look.moved(e)
            sheet.pressed(e)
            if (e.accepted || cmd) return
            const gg = win.gPending && e.text === "g"
            win.gPending = false
            if (k === Qt.Key_Down || k === Qt.Key_J) win.step(1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) win.step(-1)
            else if (k === Qt.Key_Home || gg) win.first()
            else if (e.text === "g") { win.gPending = true; gTimer.restart() }
            else if (k === Qt.Key_End || e.text === "G") win.last()
            else if (enter || e.text === "o" || e.text === "l" || k === Qt.Key_Right) store.toggle(store.index)
            else if (e.text === "h" || k === Qt.Key_Left || k === Qt.Key_Tab || k === Qt.Key_Backtab) { win.look.keyboard = true; win.toSources() }
            else if (k >= Qt.Key_1 && k <= Qt.Key_9) nav.openAt(k - Qt.Key_1)
            else if (e.text === "/") win.find()
            else if (e.text === "e") list.filter.next()
            else if (e.text === "f") store.following = !store.following
            else if (e.text === "c") win.copy()
            else if (e.text === "C") win.toClaude()
            else if (e.text === "n") win.addFile()
            else if (e.text === "d" || k === Qt.Key_Delete) win.removeFile(store.current)
            else if (k === Qt.Key_Space) win.scroll((shift ? -1 : 1) * (list.view.height - 80))
            else if (k === Qt.Key_PageDown) win.scroll(list.view.height - 80)
            else if (k === Qt.Key_PageUp) win.scroll(-(list.view.height - 80))
            else if (k === Qt.Key_Escape) {
                if (store.index >= 0 && store.shown.get(store.index).open) store.toggle(store.index)
                else if (store.words) win.searchDone(true)
                else if (store.index >= 0) store.pick(-1)
                else return
            }
            else return
            e.accepted = true
        }

        AppPrompt { id: prompt; behind: content; c: win.look; onClosed: list.forceActiveFocus() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppReload {}
}
