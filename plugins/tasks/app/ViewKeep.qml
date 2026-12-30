import QtQuick
import Quickshell
import qs.kit

// What the window shows survives Quickshell's reload on save (#4011). A change to Tasks' QML, or a task landed in dev
// (Land in dev) that touches it, reloads the window, which then opened on Needs you and lost the task that was open.
// Kept here: History's places (where the window is, with its back and forward), the picked row, the narrow page's pane
// (the note or Claude), the window, the PM column and the sidebar as shown or hidden, the type filter, and what is
// written in the page's and the PM's fields. And which field had the keys, with its cursor and a note being written,
// and the tasks' own windows (#4176): without them the field came back without the keys, and what was typed on went to
// the list's keys (1–9 a sidebar row, h back to the project and its manager), which looked as if the window jumped
// elsewhere by itself; a task's own window was gone. A PersistentProperties lives as long as the process: a first start opens
// as before.
// What is written and not sent is on disk too (#5048, the kit's AppDraft), so it outlives the process: a crash, a kill.
// Text, not arrays: a JS value can't move to the reloaded config's engine (Notifs.qml)
Scope {
    id: keep
    required property var app           // shell.qml's window
    required property var history
    required property var page          // PageLater: TaskPage, made when first used
    required property var pm            // PmLater: PmPane, the same
    required property var windows       // TaskWindows
    required property var sending       // TaskTalk's ClaudeOutbox
    required property var toast

    // The messages in every task's and project's field and those that didn't go, the notes with a conflict, and a new
    // task being typed. The tasks' own windows' too: the next start has only the main one, whose pages get them
    readonly property var unsaved: {
        const inWindows = windows.unsaved, pmFields = Object.keys(pm.drafts).length ? pm.drafts : null
        return page.unsaved || sending.unsent || inWindows.length || pmFields || pm.unsent || app.edits.unadded
            ? { page: page.unsaved, sending: sending.unsent, windows: inWindows, pm: pmFields, pmSending: pm.unsent,
                newTasks: app.edits.unadded } : null
    }
    // A window's put back in the main one: the last process's, or a task's own window's as it closes (shell.qml)
    function take(w) {
        if (w.page) page.addDrafts(w.page)
        sending.restore(w.sending)
        app.edits.addAgain(w.newTasks)
    }
    // A reload brings the fields and the tasks' own windows itself (kept, below), not the rest
    function putBack(k, reloaded) {
        if (reloaded) { sending.restore(k.sending); app.edits.addAgain(k.newTasks) }
        else {
            take(k)
            for (const w of k.windows) take(w)
            if (k.pm) pm.addDrafts(k.pm)
        }
        pm.restoreSending(k.pmSending)
        return true
    }
    AppDraft {
        id: disk
        name: "tasks"
        // Not on the first rows alone (Reads.start): one to be added inside a done task would find that one gone
        wait: !keep.live || !keep.app.whole
        value: keep.unsaved
        put: (k, reloaded) => keep.putBack(k, reloaded)
        onFailed: why => keep.toast.show(why, { danger: true })
    }
    // Sent, or not: at once on the disk, or a kill right after would bring it back to its field
    Connections { target: keep.sending; function onUnsentChanged() { disk.now() } }
    Connections { target: keep.pm.sending; function onUnsentChanged() { disk.now() } }

    // Nothing is written until the first read has put the kept view back: the new window's own first values (no
    // task open, the page's pane reset) would replace the old ones before they are read
    property bool live: false
    readonly property bool reloaded: kept.places !== ""      // Quickshell's reload: there is a view to go back to
    // The window shown or hidden, written from the store's load on: before it, the new window's own first show
    property bool watching: false

    PersistentProperties {
        id: kept
        reloadableId: "tasksView"
        property string places: ""      // History's places as JSON; "": none kept (a first start)
        property int at: -1
        property int current: -1
        property string pickedId: ""   // its task: the landing that reloads the window moves rows too (#4766)
        property bool keys: false
        property int pane: 0
        property string pmChoice: ""    // the window's null, true, false as "", "on", "off"
        property string pmKept: "null"  // the window's, as JSON: the manager a narrowed window stayed on (#6339)
        property string sidebarChoice: ""
        property string kindFilter: ""
        property string draft: ""       // a Tasks before #4764's: the field's words alone, whoever's they were
        property string pmDraft: ""
        property string drafts: ""      // TaskPage.drafts as JSON: every task's message and note not yet sent or saved
        property string pmDrafts: ""    // PmPane.drafts as JSON: every project's message to its manager
        property bool hidden: false
        property string field: ""       // TaskPage.field as JSON
        property bool pmTyping: false
        property int pmCursor: 0
        property string windows: "[]"   // TaskWindows.kept as JSON
        property string front: ""       // the window last in front: "" the main one, else a task's own window's task id
        // A window closed (hidden, shell.qml) stays so: the reloaded one would show on the desktop by itself
        onLoaded: { if (hidden) keep.app.visible = false; keep.watching = true }
    }

    function parse(text, empty) { try { return text ? JSON.parse(text) : empty } catch (e) { return empty } }
    function choice(v) { return v === null || v === undefined ? "" : v ? "on" : "off" }
    function unchoice(s) { return s === "" ? null : s === "on" }

    function savePlaces() {
        if (!live) return
        kept.places = JSON.stringify(history.places)
        kept.at = history.at
    }
    Connections {
        target: keep.app
        function onVisibleChanged() { if (keep.watching) kept.hidden = !keep.app.visible }
        function onPmChoiceChanged() { if (keep.live) kept.pmChoice = keep.choice(keep.app.pmChoice) }
        function onPmKeptChanged() { if (keep.live) kept.pmKept = JSON.stringify(keep.app.pmKept) }
        function onSidebarChoiceChanged() { if (keep.live) kept.sidebarChoice = keep.choice(keep.app.sidebarChoice) }
        function onKindFilterChanged() { if (keep.live) kept.kindFilter = keep.app.kindFilter }
        function onCurrentChanged() { if (keep.live) kept.current = keep.app.current }
        function onPickedIdChanged() { if (keep.live) kept.pickedId = keep.app.pickedId }
        function onKeysChanged() { if (keep.live) kept.keys = keep.app.keys }
        function onInFrontChanged() { if (keep.live && keep.app.inFront) kept.front = "" }
    }
    Connections {
        target: keep.page
        function onPaneChanged() { if (keep.live) kept.pane = keep.page.pane }
        function onDraftsChanged() { if (keep.live) kept.drafts = JSON.stringify(keep.page.drafts) }
        function onFieldChanged() { if (keep.live) kept.field = JSON.stringify(keep.page.field) }
    }
    Connections {
        target: keep.pm
        function onDraftsChanged() { if (keep.live) kept.pmDrafts = JSON.stringify(keep.pm.drafts) }
        function onTypingChanged() { if (keep.live) kept.pmTyping = keep.pm.typing }
        function onCursorChanged() { if (keep.live) kept.pmCursor = keep.pm.cursor }
    }
    Connections {
        target: keep.windows
        function onKeptChanged() { if (keep.live) kept.windows = JSON.stringify(keep.windows.kept) }
        function onFronted(id) { if (keep.live) kept.front = id }
    }

    // shell.qml's first read: the kept view put back, true when there was one to go to (else the window picks its
    // own, Needs you or Today, as on a first start)
    function restore() {
        // Read before anything is set: opening the task resets the page's pane
        const k = { at: kept.at, current: kept.current, pickedId: kept.pickedId, keys: kept.keys, pane: kept.pane, pmChoice: kept.pmChoice,
                    sidebarChoice: kept.sidebarChoice, kindFilter: kept.kindFilter, draft: kept.draft, pmDraft: kept.pmDraft,
                    pmTyping: kept.pmTyping, pmCursor: kept.pmCursor, front: kept.front }
        const field = parse(kept.field, null), windows = parse(kept.windows, [])
        const places = parse(kept.places, [])
        const p = places[k.at]
        // A wide window's is null; one narrowed as it started has "" for the list, which wasn't the user's
        app.pmChoice = unchoice(k.pmChoice)
        app.pmKept = app.pmWide ? null : parse(kept.pmKept, null)
        app.sidebarChoice = unchoice(k.sidebarChoice)
        // Each thread's own (#4764), put back before a task or project is open: opening one brings its own to the field
        const drafts = parse(kept.drafts, null), pmDrafts = parse(kept.pmDrafts, null)
        page.keepDrafts(drafts)
        pm.keepDrafts(pmDrafts)
        let back = false
        if (p && history.exists(p)) {
            history.places = places
            history.at = k.at
            history.go(p)
            // After the view: picking one sets the filter's row back to the first
            // A view kept by a Tasks before #4764: its one line of words, to the task open now as before
            if (!drafts && k.draft) page.made().draft = k.draft
            if (!pmDrafts && k.pmDraft) pm.made().draft = k.pmDraft
            app.setKindFilter(k.kindFilter)
            app.repick(k.pickedId, k.current)       // -1: none picked (#4156)
            app.keys = k.keys
            if (k.pane) page.made().pane = k.pane
            back = true
        }
        // The field that had the keys gets them again, once the page and the manager are laid out (history.go above
        // took the keys back to the list); the tasks' own windows open again, the one in front last
        Qt.callLater(() => {
            if (back) page.resumeField(field)
            if (back && app.pmShown) { if (k.pmTyping) pm.focusField(); const p = pm.made(); p.cursor = Math.min(k.pmCursor, p.draft.length) }
            const later = windows.filter(w => w.id === k.front), first = windows.filter(w => w.id !== k.front)
            keep.windows.reopen(first.concat(later))
            if (k.front === "" && windows.length) keep.windows.raiseMain()
        })
        live = true
        // What was put back is kept again as it is now
        savePlaces()
        kept.current = app.current; kept.pickedId = app.pickedId; kept.keys = app.keys; kept.pane = page.pane
        kept.pmChoice = choice(app.pmChoice); kept.pmKept = JSON.stringify(app.pmKept); kept.sidebarChoice = choice(app.sidebarChoice); kept.kindFilter = app.kindFilter
        kept.drafts = JSON.stringify(page.drafts); kept.pmDrafts = JSON.stringify(pm.drafts); kept.draft = ""; kept.pmDraft = ""
        kept.field = JSON.stringify(field); kept.pmTyping = k.pmTyping; kept.pmCursor = k.pmCursor
        return back
    }
}
