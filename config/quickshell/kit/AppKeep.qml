import QtQuick
import Quickshell

// An app's place kept over Quickshell's reload on save (#4178). A change to the app's QML, or a task landed in dev that
// touches it, reloads the window, which then started over: Files back in its first folder, Mail in the inbox. The app
// binds `state` to where it is (plain values: a folder, the picked row's id, a field's text and cursor), and puts it
// back from `loaded(kept)`, which comes once Quickshell has loaded, on a first start too (kept null: start as before).
// Tasks' ViewKeep (#4011) is the same idea, written before this.
//
// A PersistentProperties lives as long as the process, so a first start has nothing kept. Its text is JSON: a JS value
// can't move to the reloaded config's engine (Notifs.qml).
Scope {
    id: keep
    // The app's own name for it, the same in every reload (two AppKeeps in one config need two)
    required property string name
    // Where the app is now, as an object of plain values; written each time it changes, once live
    property var state: null
    // The app puts the place back later (its rows read first): it calls done() then. Until done (or loaded's handlers,
    // when false) nothing is written, so the new window's own first values (no folder, nothing picked) can't replace
    // the kept ones before they are read
    property bool wait: false
    readonly property bool live: _live
    property bool _live: false

    // kept: the state before the reload, null on a first start
    signal loaded(var kept)

    function done() {
        if (_live) return
        _live = true
        write()
    }
    function write() { if (_live) store.text = state === null || state === undefined ? "" : JSON.stringify(state) }
    onStateChanged: write()
    // Not live yet, and something is already known that the next window must hear, should another reload come first
    // (Notes closed meanwhile, #5084): put in what the last one kept. From loaded on: before it there is nothing to add to
    function amend(more) { if (!_live && store.text) store.text = JSON.stringify(Object.assign(JSON.parse(store.text), more)) }

    PersistentProperties {
        id: store
        reloadableId: "appKeep:" + keep.name
        property string text: ""
        // Comes after the config's Component.onCompleted, on a first start (nothing kept) and after each reload
        onLoaded: {
            let k = null
            try { k = text ? JSON.parse(text) : null } catch (e) { k = null }
            keep.loaded(k)
            if (!keep.wait) keep.done()
        }
    }
}
