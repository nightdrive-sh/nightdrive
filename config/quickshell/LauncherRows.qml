import QtQuick
import Quickshell
import "LauncherRows.js" as Rows

// The launcher's rows as its list has them, and the one place that decides what a change in them does to the selection
// and the scroll (#6380). LauncherSearch's items() makes the rows anew whenever anything it reads changes, and most of
// that isn't the user's doing: any file made in the home folder has Quickshell read the .desktop files again (it watches
// their parent folders too), an app found in two folders then gets a new entry, a Hub syncs, a display comes. A list
// given a new array starts over from its top, so browsing Apps jumped back to the first row.
//
// - The user typed or went to another level: the list starts over, as it should (Launcher.qml then selects the row).
// - Anything else: the rows that stayed are kept as they are and only the changed ones are drawn. The selection stays on
//   its row, wherever that is now, or goes to the nearest one if it is gone, and what is on the screen stays in place.
//   A search whose hits still come in stays on the best one, until the user picks a row (Launcher's `chosen`).
//
// So a level's file changes its data and need do nothing about the selection.
Item {
    id: root
    required property var launcher
    required property var list                // LauncherList
    readonly property var fresh: launcher.freshRows()
    property var rows: []                     // the launcher's `results`
    readonly property ScriptModel model: ScriptModel { objectProp: "rowKey" }

    // The list's currentIndex moves with the rows under it: not the user leaving a field (LauncherList asks)
    property bool settling: false
    property bool again: false                // the rows changed once more while they were being settled
    property string level: ""                 // what the rows were made for
    property string query: ""

    onFreshChanged: settle()
    function settle() {
        if (settling) { again = true; return }
        const L = launcher
        // Text typed into a form's field, or cleared from it, isn't a search
        const typed = L.query !== query && !L.holdIndex && L.fieldRow === null
        const anew = L.level !== level || typed
        level = L.level
        query = L.query
        settling = true
        try { if (anew) startOver(fresh); else follow(fresh) } finally { settling = false }
        if (again) { again = false; settle() }
    }

    function startOver(now) {
        // The same hits: the list may still be scrolled away from the first, which is about to be selected
        if (Rows.sameList(rows, now)) { if (launcher.fieldRow === null) list.positionViewAtBeginning(); return }
        const next = Rows.keyed(now)
        list.model = null                     // or each row removed and added would be laid out one by one
        rows = next
        model.values = []
        model.values = next
        list.model = model
        list.currentIndex = next.length ? 0 : -1
        launcher.fieldAt = -1                 // the last level's field: nothing of it goes to this one's
        launcher.leaveField()
    }

    function follow(now) {
        const L = launcher, old = rows, next = Rows.reuse(old, Rows.keyed(now))
        if (next.length === old.length && next.every((r, i) => r === old[i])) return
        const i = list.currentIndex, at = Rows.byKey(next)
        const top = list.contentY <= list.originY + 1
        // A search's hits still coming in: on the best one, unless the user has already picked a row themselves
        const first = top && i === firstOf(old) && !L.chosen && L.query !== "" && L.fieldRow === null
        const field = L.fieldAt >= 0 && old[L.fieldAt] ? at[old[L.fieldAt].rowKey] : undefined
        const anchor = top ? null : anchorRow(old, at)

        rows = next
        model.values = next
        list.forceLayout()                    // the list takes the change in only now, and moves its currentIndex by it
        const to = !next.length ? -1 : first ? firstOf(next) : selectable(next, Rows.place(old, i, at, next.length))
        if (list.currentIndex !== to) list.currentIndex = to
        if (anchor) {
            // Not yet laid out if it moved far: then brought near first
            if (!list.itemAtIndex(anchor.index)) list.positionViewAtIndex(anchor.index, ListView.Beginning)
            const item = list.itemAtIndex(anchor.index)
            if (item) list.contentY = item.y - anchor.offset
            list.returnToBounds()
            // The selected row moved among those in sight (Ctrl+↑ ↓): it stays in sight, as far as it went
            if (anchor.carried) list.positionViewAtIndex(to, ListView.Contain)
        } else {
            list.positionViewAtBeginning()
            if (!first && to >= 0) list.positionViewAtIndex(to, ListView.Contain)
        }
        // The field typed into is gone: its text would become a search. Not cleared here, as the rows are being made of it
        if (L.fieldAt >= 0 && field === undefined && L.query !== "") Qt.callLater(L.clearQuery)
        L.fieldAt = field === undefined ? -1 : field
        L.leaveField()
    }

    // The row the view is held by: the selected one while it is in sight, else the first in sight that stays. Nor the
    // selected one when it is what moved past the others: they would seem to move, and it to stand still
    function anchorRow(old, at) {
        const seen = []
        let own = -1
        for (let k = 0; k < old.length; k++) {
            const item = list.itemAtIndex(k)
            if (!item || at[old[k].rowKey] === undefined) continue
            const offset = item.y - list.contentY
            if (offset + item.height <= 0 || offset >= list.height) continue
            if (k === list.currentIndex) own = seen.length
            seen.push({ index: at[old[k].rowKey], offset: offset, carried: false })
        }
        if (own < 0) return seen.length ? seen[0] : null
        const row = seen[own]
        if (seen.every((r, k) => k === own || (k < own) === (r.index < row.index))) return row
        const other = seen[own === 0 ? 1 : 0]
        other.carried = true
        return other
    }

    // Which row is at the top of what is in sight, by its key, and how far down it starts (automated testing: rows() over IPC)
    function view() {
        let i = list.indexAt(1, list.contentY)
        if (i < 0) i = list.indexAt(1, list.contentY + list.spacing + 1)      // between two rows
        const item = list.itemAtIndex(i)
        return item ? { top: rows[i].rowKey, offset: Math.round(item.y - list.contentY) } : {}
    }

    function firstOf(rows) { return selectable(rows, 0) }
    // Row i, or the nearest the keys can stand on: below it, else above
    function selectable(rows, i) {
        for (let k = i; k < rows.length; k++) if (!launcher.fixedRow(rows[k])) return k
        for (let k = i - 1; k >= 0; k--) if (!launcher.fixedRow(rows[k])) return k
        return 0
    }
}
