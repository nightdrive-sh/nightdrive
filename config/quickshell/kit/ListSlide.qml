import QtQuick

// A row moved with the keys (⌥↑ ⌥↓) slides into its new place, and the rows it passes into theirs, instead of jumping
// (#5162). Our lists' models are JS arrays, replaced whole on every change, so a ListView's own move and displaced
// transitions never run: its delegates are made anew. This remembers where each row was (by a key of its own, a task's
// id), and once the new rows are laid out moves each that changed place back to where it was with a Translate and lets
// it go to zero. A drag isn't given it: the row is already where the pointer left it.
//
//     ListSlide { id: slide; rows: list.contentItem; layout: () => list.forceLayout(); key: item => item.task ? item.task.id : undefined }
//     slide.move(movedKey, () => { …the model changed… })        // or, for rows that come later:
//     slide.remember(movedKey) … onRowsChanged: slide.play()
//
// A new move while one slides finishes it at once (a key held down never lags behind), and the rows' places are taken
// as laid out, never as drawn mid-slide.
QtObject {
    id: root
    property Item rows: null                // the item whose children are the rows: a ListView's contentItem, a Column
    property var layout: null               // lays the new rows out at once: the view's or Column's forceLayout
    property var key: item => undefined     // a row's key, undefined for what isn't a row (a heading, a highlight)
    // What slides, a child of the row: a delegate with a heading of its own over its row (shown only on a group's first)
    // gives the row, so the heading stays where it is and the row is measured without it
    property var part: item => item
    property int duration: 150
    property bool enabled: true
    property real progress: 0               // 1 where a row was, 0 where it is: every row's Translate follows it
    readonly property bool sliding: anim.running

    property var _moving: []                // { item, part, t, z } of the rows sliding now
    readonly property NumberAnimation anim: NumberAnimation {
        target: root; property: "progress"; from: 1; to: 0
        duration: root.duration; easing.type: Easing.OutCubic
        onFinished: root.finish()
    }
    readonly property Component translate: Component {
        Translate { property real off: 0; y: off * root.progress }
    }

    // The places of the rows laid out now, by key: in the rows' own coordinates, so the scroll doesn't count
    function places() {
        const at = {}
        if (!rows) return at
        const kids = rows.children
        for (let i = 0; i < kids.length; i++) {
            const k = key(kids[i])
            if (k !== undefined && k !== null && kids[i].visible) at[k] = place(kids[i])
        }
        return at
    }
    function place(item) {
        const p = part(item)
        return p && p !== item ? item.y + p.y : item.y
    }

    // The running slide ends where it was going
    function finish() {
        const moving = _moving
        _moving = []                        // first: a row that throws below never holds the next move back
        anim.stop()
        progress = 0
        // A read may have replaced the rows meanwhile: the old row and its Translate are gone already
        for (const m of moving) {
            try { m.part.transform = []; m.item.z = m.z } catch (e) {}
            try { if (m.t) m.t.destroy() } catch (e) {}
        }
    }

    // Where the rows are now, before they change: `lifted` is the moved one's key (drawn over those it passes). For a
    // change that comes later (a command, then a read), play() once the new rows are there; it is kept for `patience` ms
    function remember(lifted) {
        finish()
        _was = enabled && rows ? places() : null
        _lifted = lifted
        _since = Date.now()
    }
    property var _was: null
    property var _lifted: undefined
    property real _since: 0
    property int patience: 3000

    // Each row whose place changed since remember() slides there from the old one. Rows that came unchanged (a read
    // from before the move was written) leave it remembered for the next
    function play() {
        if (!_was || !rows) return
        if (Date.now() - _since > patience) { _was = null; return }
        finish()
        if (layout) layout(); else rows.ensurePolished()
        const kids = rows.children, moving = []
        for (let i = 0; i < kids.length; i++) {
            const item = kids[i], k = key(item)
            if (k === undefined || k === null || !(k in _was) || !item.visible) continue
            const p = part(item) || item
            if (p !== item) item.ensurePolished()           // its own layout: a heading come or gone over the row
            const off = _was[k] - place(item)
            // A row whose transform is its own isn't ours to replace
            if (Math.abs(off) < 0.5 || p.transform.length) continue
            const t = translate.createObject(p, { off: off })
            p.transform = [t]
            moving.push({ item: item, part: p, t: t, z: item.z })
            if (k === _lifted) item.z = item.z + 1
        }
        if (!moving.length) return
        _was = null
        _moving = moving
        anim.restart()
    }

    function forget() { _was = null }

    // `change` replaces the rows at once: remember, change, play
    function move(lifted, change) {
        remember(lifted)
        change()
        play()
        forget()
    }
    // The same for rows rebuilt a moment later (a binding's rows, laid out after the event)
    function moveSoon(lifted, change) {
        remember(lifted)
        const r = change()
        Qt.callLater(() => { root.play(); root.forget() })
        return r
    }
}
