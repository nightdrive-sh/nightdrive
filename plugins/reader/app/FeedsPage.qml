import QtQuick
import qs
import qs.kit

// Every feed, in the content area (#5457): the sidebar shows a few (FeedOrder.js), its More row and ⌘, open this. In
// the sidebar's order, new stories first. j k move, l ⏎ o → open a feed's stories (Esc there comes back here), h ←
// go back to what was open before; s, ⇧↓ ⇧↑, ⌘A and Ctrl-click mark several, d removes the marked ones (or the
// picked one) after asking, r renames, n + add. It replaced the ⌘, Feeds panel, which listed the feeds to remove
// them: this does that and more, so one place has them.
FocusScope {
    id: root
    required property QtObject c
    required property var app               // the window: feedList, openFeed(), back from the page, ask*()
    readonly property var feeds: app.feedList
    property int current: 0
    // The pick by its feed: a fetch or a removal reorders the list, and the keys stay on the feed, not on its row
    property string currentId: ""
    onCurrentChanged: currentId = feeds[current] ? feeds[current].id : ""
    property var marked: ({})               // {feed id: true}: kept by id, so a reload or a new order keeps them
    readonly property var markedIds: feeds.filter(f => marked[f.id] === true).map(f => f.id)
    readonly property int sideMargin: width >= 880 ? 40 : 24
    property bool gPending: false

    // The page opened: back from the feed it opened (from), on that feed with the marks as they were; else afresh,
    // on the first with none marked, so d never takes marks made long before and out of mind
    function show(fromId) {
        const i = fromId ? feeds.findIndex(f => f.id === fromId) : -1
        if (i < 0) clearMarks()
        current = Math.max(0, i)
        currentId = feeds[current] ? feeds[current].id : ""
        Qt.callLater(() => view.positionViewAtIndex(current, ListView.Contain))
    }
    function pick(i) {
        current = Math.max(0, Math.min(feeds.length - 1, i))
        view.positionViewAtIndex(current, ListView.Contain)
    }
    function open(i) { if (feeds[i]) app.openFeed(feeds[i].id) }
    function menu(i, item, pos) { if (feeds[i]) app.feedMenu(app.sourceOf(feeds[i].id), item, pos) }

    // Marks, as Recorder's and Tasks' (RecordingMarks.qml)
    function set(id, on) { const m = Object.assign({}, marked); if (on) m[id] = true; else delete m[id]; marked = m }
    function toggleAt(i) { if (feeds[i]) set(feeds[i].id, marked[feeds[i].id] !== true) }
    function markMove(d) { if (feeds[current]) set(feeds[current].id, true); pick(current + d); if (feeds[current]) set(feeds[current].id, true) }
    function markTo(i, add) {
        const m = add ? Object.assign({}, marked) : {}
        for (let j = Math.min(current, i); j <= Math.max(current, i); j++) if (feeds[j]) m[feeds[j].id] = true
        marked = m
    }
    function clearMarks() { if (Object.keys(marked).length) marked = ({}) }
    // A feed gone (removed here or by hand) loses its mark; the pick stays in the list
    onFeedsChanged: {
        const m = {}
        let gone = false
        for (const id in marked) { if (feeds.some(f => f.id === id)) m[id] = true; else gone = true }
        if (gone) marked = m
        const at = feeds.findIndex(f => f.id === currentId)
        if (at >= 0) current = at
        else current = Math.max(0, Math.min(current, feeds.length - 1))
        currentId = feeds[current] ? feeds[current].id : ""
    }
    // d: the marked feeds, else the picked one; the window asks first (ConfirmPanel)
    function remove() {
        const ids = markedIds.length ? markedIds : feeds[current] ? [feeds[current].id] : []
        if (ids.length) app.askRemoveFeeds(ids)
    }

    Keys.onPressed: e => key(e)
    // The page's keys; the window's IPC feedsKey hands a test's here too
    function key(e) {
        const k = e.key
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        const gg = gPending && e.text === "g"
        gPending = false
        if (ctrl && k === Qt.Key_A) { const m = {}; for (const f of feeds) m[f.id] = true; marked = m }
        else if (ctrl && k === Qt.Key_Backspace) remove()
        else if (ctrl) { app.windowKey(e); return }
        else {
            app.look.moved(e)
            if (gg) pick(0)
            else if (e.text === "g") gPending = true
            else if (e.text === "G" || k === Qt.Key_End) pick(feeds.length - 1)
            else if (k === Qt.Key_Home) pick(0)
            else if (e.text === "s") { toggleAt(current); pick(current + 1) }
            else if ((k === Qt.Key_Down && shift) || e.text === "J") markMove(1)
            else if ((k === Qt.Key_Up && shift) || e.text === "K") markMove(-1)
            else if (k === Qt.Key_Down || k === Qt.Key_J) pick(c.stepFrom(view, current, 1))
            else if (k === Qt.Key_Up || k === Qt.Key_K) pick(c.stepFrom(view, current, -1))
            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_O) open(current)
            else if (k === Qt.Key_Left || k === Qt.Key_H) app.leaveFeeds()
            else if (k === Qt.Key_Escape && markedIds.length) clearMarks()
            else if (k === Qt.Key_Escape) app.leaveFeeds()
            else if (e.text === "d" || k === Qt.Key_Delete) remove()
            else if (e.text === "r" || k === Qt.Key_F2) { if (feeds[current]) app.askRename(app.sourceOf(feeds[current].id)) }
            else if (e.text === "+") app.addFeed()
            else { app.windowKey(e); return }
        }
        e.accepted = true
    }

    // The kit's page header, as the shelf's: how many, how many marked, and Add and Fetch now at its right
    AppPageHeader {
        id: header
        width: root.width
        indent: root.sideMargin
        c: root.c
        title: "Feeds"
        subtitle: !root.feeds.length ? "" : root.markedIds.length ? root.markedIds.length + " of " + root.feeds.length + " marked"
                  : root.feeds.length + (root.feeds.length === 1 ? " feed" : " feeds") + "  ·  fetched every half hour"
        subtitleShort: true
        OfflineMark { c: root.c; visible: root.app.store.offline }
        AppIconButton { c: root.c; glyph: "refresh-cw"; tip: root.app.store.fetching ? "Fetching…" : "Fetch now"; keys: "⌘R"; onClicked: root.app.refresh() }
        AppIconButton { c: root.c; glyph: "plus"; tip: "Add a feed"; keys: "n  +"; tipAlign: "right"; onClicked: root.app.addFeed() }
    }
    Rectangle { x: root.sideMargin; y: header.height + 18; width: root.width - 2 * root.sideMargin; height: 1; color: c.divider }

    ListView {
        id: view
        TouchScroll { view: view }
        AppBlankTap { view: view; onBlank: root.clearMarks() }      // a click beside the rows lets go of the marks
        x: root.sideMargin - 16
        y: header.height + 26
        width: root.width - 2 * root.sideMargin + 32
        height: root.height - y
        clip: true
        spacing: 2
        model: root.feeds
        currentIndex: root.current
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        delegate: FeedRow { c: root.c; page: root }
        // Under the last row, how much is kept for reading offline; the README has import and export
        footer: Item {
            width: view.width; height: limit.height + 64
            OfflineLimit { id: limit; x: 16; y: 36; width: Math.min(parent.width - 32, 640); c: root.c; app: root.app }
        }
    }

    AppEmpty {
        visible: root.app.store.loaded && root.feeds.length === 0
        anchors.centerIn: view
        c: root.c
        room: view.width
        title: "No feeds yet"
        text: "n adds one: a feed's address, or a site's. Or in a terminal: reader import FILE.opml."
    }
}
