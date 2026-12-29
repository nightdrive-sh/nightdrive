import QtQuick

// Where the window has been, as a browser's history (#3976): the mouse's back and forward buttons step through it.
// A place is the view on show (a sidebar row, or the search with its words) and the task open on it, if any. Every
// change of place that wasn't a step here adds one after the current place and drops what was ahead, as a browser
// does. A place gone meanwhile (a project deleted, a task trashed) is passed over.
QtObject {
    id: root
    required property var app           // the window: view, openId, sources, tasks, pickSource(), pinner …
    readonly property int most: 100     // places kept: the oldest go first

    property var places: []
    property int at: -1
    property bool stepping: false       // a step's own changes aren't new places
    signal moved()                      // places or at changed (ViewKeep keeps them, #4011)

    readonly property bool canBack: next(-1) >= 0
    readonly property bool canForward: next(1) >= 0

    function here() {
        const v = app.view
        return { kind: v.kind || "", id: v.id || "", query: v.kind === "search" ? app.query : "", openId: app.openId }
    }
    function same(a, b) { return a.kind === b.kind && a.id === b.id && a.openId === b.openId }

    // shell.qml calls this (later) when the view or the open task changes: pickSource changes both in one go, and
    // one place is kept for it
    function note() {
        if (stepping || !app.opened) return
        const p = here()
        if (!p.kind) return
        const last = places[at]
        // The same place: only the search's words are kept up to date, so a step back to it finds them
        if (last && same(last, p)) { if (p.query !== last.query) { last.query = p.query; moved() } return }
        const kept = places.slice(Math.max(0, at + 1 - most + 1), at + 1)
        kept.push(p)
        places = kept
        at = kept.length - 1
        moved()
    }

    // Whether the place can still be shown: its project and its task still there
    function exists(p) {
        if (p.openId && !app.tasks.some(t => t.id === p.openId)) return false
        if (p.kind === "search") return true
        if (p.kind === "list") return app.lists.some(l => l.id === p.id)
        if (p.kind === "archived") return app.lists.some(l => l.archived)      // under a closed More too (#5910)
        return app.sources.some(s => s.kind === p.kind && (s.id || "") === p.id)
    }

    function back() { step(-1) }
    function forward() { step(1) }
    // The place a step that way comes to: its index, -1 for none
    function next(d) {
        let i = at + d
        while (i >= 0 && i < places.length && !exists(places[i])) i += d
        return i < places.length ? i : -1
    }
    function step(d) {
        const i = next(d)
        if (i < 0) return false
        at = i
        go(places[i])
        moved()
        return true
    }

    function go(p) {
        stepping = true
        const a = app
        if (p.kind === "search") {
            a.openId = ""
            a.searching = true
            a.query = p.query
            a.current = 0
        } else if (p.kind === "list") {
            a.pinner.show(p.id)             // a project folded under More stays on show, as ⌘K's
        } else if (p.kind === "archived") {
            a.pinner.showArchived()
        } else {
            const i = a.sources.findIndex(s => s.kind === p.kind && (s.id || "") === p.id)
            if (i >= 0) a.pickSource(i)
        }
        a.openId = p.openId
        a.keysBack()
        stepping = false
    }
}
