import QtQuick

// A view's scroll put back at the start (#5905), for an app's place (AppPlace): `place` goes in its state, and
// `resume(place)` puts it back. At a start the rows, a message's pictures and the window's own size come one after the
// other, and each may move the view or leave too little to scroll: the place holds (held) until they have settled,
// and is what `place` says meanwhile, so a second crash right then doesn't lose it. The user's own scroll lets it go.
//
// A list whose rows have ids (`ids`) is kept by the row at its top and how far that is scrolled past: rows differ in
// height (a ListView's own contentY is then a guess), and new ones come above. Without ids it is the distance from the
// top.
Item {
    id: root
    required property var view              // a ListView, a GridView or another Flickable; may change (Files' list, grid, columns)
    property var ids: null                  // the rows' ids in order
    // What the view shows (a folder, a thread): once that is another, a place still held isn't its
    property string of: ""
    onOfChanged: held = null
    property var held: null
    readonly property var place: held || now()

    readonly property int settleMs: 1500    // with nothing moving any more
    readonly property int maxRounds: 5      // and at most that many times it, for what never comes
    property int rounds: 0

    function now() {
        const v = view
        if (!v) return null
        if (!ids) return { y: Math.round(v.contentY - v.originY) }
        // Between two rows: the one after the gap. In the room above the first: the list is at its top
        const y = v.contentY
        const i = v.count ? v.indexAt(v.width / 2, y) : -1, n = i >= 0 ? i : v.count ? v.indexAt(v.width / 2, y + (v.spacing || 0) + 1) : -1
        const row = n >= 0 ? v.itemAtIndex(n) : null
        return row && ids[n] !== undefined ? { id: ids[n], dy: Math.round(y - row.y), row: n } : null
    }
    function resume(at) {
        if (!at || (at.id === undefined && !(at.y > 0))) return
        rounds = 0
        held = at
        laying.restart()
        put()
        settle.restart()
    }
    property bool putting: false
    property real putAt: 0
    function put() {
        if (!view || !held) return
        putting = true
        scrollTo(view, held)
        putAt = view.contentY
        putting = false
    }
    function scrollTo(v, at) {
        if (typeof v.forceLayout === "function") v.forceLayout()
        const last = v.originY + Math.max(-v.topMargin, v.contentHeight + v.bottomMargin - v.height)
        if (at.id === undefined) { v.contentY = Math.min(v.originY + at.y, last); return }
        if (!v.count || !ids) return
        // The row gone: the one in its place now
        const i = ids.indexOf(at.id)
        v.positionViewAtIndex(i >= 0 ? i : Math.min(at.row, v.count - 1), ListView.Beginning)
        // The end of the list holds the row lower than it was
        v.contentY = Math.min(v.contentY + (i >= 0 ? at.dy : 0), Math.max(v.contentY, v.originY + v.contentHeight + v.bottomMargin - v.height))
    }
    function there() {
        const v = view
        return held.id !== undefined ? v.count > 0 : v.contentHeight + v.bottomMargin - v.height >= held.y
    }
    Timer {
        id: settle
        interval: root.settleMs
        onTriggered: if (!root.held || root.there() || ++root.rounds >= root.maxRounds) root.held = null; else restart()
    }
    // Rows, a picture or another size came: put back once more. A list's height is a sign only while it stands where
    // it was put (its rows got their own heights), as it is guessed anew while one scrolls too
    property bool due: false
    function moved() { if (held) { due = true; Qt.callLater(again) } }
    // Moved with none of that: a list lays itself out for a moment after put() (it goes to its picked row, say), and is
    // put back; later than that it is the user, who has it from there
    Timer { id: laying; interval: 300 }
    function scrolled() { if (held && !putting) Qt.callLater(laying.running ? put : letGo) }
    function letGo() { if (!due && !laying.running) held = null }
    function again() { due = false; if (held) { laying.restart(); put(); settle.restart() } }
    Connections {
        target: root.view
        ignoreUnknownSignals: true          // model, count: a ListView's
        function onContentYChanged() { root.scrolled() }
        function onContentHeightChanged() { if (!root.ids || root.view.contentY === root.putAt) root.moved() }
        function onHeightChanged() { root.moved() }
        function onWidthChanged() { root.moved() }
        function onModelChanged() { root.moved() }
        function onVisibleChanged() { root.moved() }
    }
}
