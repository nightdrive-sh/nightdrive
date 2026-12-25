import QtQuick
import Quickshell
import qs.kit

// Where Logs is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the log open, the filter, the
// picked entry, open or folded, the list's scroll, and the sidebar with its folds. While it follows, the list is at its
// end and nothing of it is kept. After the user closed the window the sidebar stays as it was, its log followed anew.
// An entry has no id of its own that outlasts the window: it is known by its time and words (keyAt). One that is gone (a
// log rotated, or a thousand entries later) leaves the log at its end.
Scope {
    id: root
    required property var store
    required property var nav             // SourceSidebar
    required property var list            // EntryList
    required property var keys            // the window's AppKeys

    function close() { place.close() }
    function leave() { place.leave() }

    readonly property var folds: ["ownOpen", "unitsOpen", "containersOpen", "remoteOpen", "webOpen"]
    function folded() { const f = {}; for (const k of folds) f[k] = nav[k]; return f }

    function keyAt(i) {
        const r = i >= 0 && i < store.shown.count ? store.shown.get(i) : null
        return r ? r.day + " " + r.time + " " + r.who + " " + r.message.slice(0, 200) : undefined
    }
    function find(key) { for (let i = 0; i < store.shown.count; i++) if (keyAt(i) === key) return i; return -1 }
    KeepScroll {
        id: scroll
        view: root.list.view
        // As a list of every row's key, but each made only as it is asked for: thousands of them, with more by the second
        ids: new Proxy({}, { get: (t, i) => i === "indexOf" ? root.find : root.keyAt(Number(i)) })
        of: root.store.source + " " + root.store.level + " " + root.store.words
    }

    property var kept: null
    AppPlace {
        id: place
        name: "logs"
        wait: true
        rest: ({ source: root.store.source, folds: root.folded(), sidebar: root.keys.sidebarChoice })
        state: {
            const s = root.store, i = s.index
            return {
                source: s.source, level: s.level, words: s.words, folds: root.folded(), sidebar: root.keys.sidebarChoice,
                following: s.following, entry: i >= 0 ? root.keyAt(i) : "", open: i >= 0 && i < s.shown.count && s.shown.get(i).open,
                scroll: s.following ? null : scroll.place
            }
        }
        onLoaded: k => {
            const s = root.store
            if (!k || !k.source) { done(); return }
            for (const f of root.folds) if (k.folds && typeof k.folds[f] === "boolean") root.nav[f] = k.folds[f]
            if (k.sidebar === false) root.keys.sidebarChoice = false
            s.level = k.level || "debug"
            s.words = k.words || ""
            root.list.filter.field.text = s.words
            root.kept = k
            s.open(k.source)
        }
    }

    // Asked for another log, or the user went somewhere before it was back: that is where they are
    function drop() { if (kept) { kept = null; place.done() } }
    Connections {
        target: root.store
        enabled: root.kept !== null
        function onSourceChanged() { if (root.store.source !== root.kept.source) root.drop() }
        function onIndexChanged() { if (root.store.index >= 0) root.drop() }
        function onAdded() { if (root.kept.following === false) root.putBack(); if (root.kept) quiet.restart() }
        function onLoadingChanged() { if (!root.store.loading) quiet.restart() }
        function onErrorChanged() { root.gone() }
        function onSourcesChanged() { root.gone() }
    }
    // The log itself is gone (a file taken away, a container removed), not one that only can't be read
    function gone() {
        const s = store
        if (!s.error || !s.sources.length || s.sources.some(x => x.id === s.source)) return
        drop()
        s.open("journal:user")
    }
    // The first entries come in bursts, and the kept one may be in any of them; another computer's take their time
    Timer { id: quiet; interval: root.store.all.length ? 600 : 15000; onTriggered: root.drop() }
    function putBack() {
        const k = kept, i = k.entry ? find(k.entry) : -1
        if (i < 0 && (k.entry || !k.scroll || find(k.scroll.id) < 0)) return
        kept = null
        store.following = false
        if (i >= 0) { store.pick(i); if (k.open) store.shown.setProperty(i, "open", true) }
        scroll.resume(k.scroll)
        place.done()
    }
}
