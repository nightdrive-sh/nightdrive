import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "FrontLayout.js" as Layout

// The front page of a source (New, Saved, a feed): its stories laid out a page at a time (FrontLayout.js), turned left
// and right like a magazine's, or as a list (StoryList.qml, listMode), picked at the header's right (⇧F ⇧L). The
// keyboard's story (current) has a frame while the keys are in use, and the arrows move it by where the stories
// are (move), on to the next page at the edge. The list, where there is room
// (split), is a narrow column with the keyboard's story beside it in an article's type (ArticleView's preview), as
// Inbox's messages: the story picked is read, and Enter or a double click opens it in the whole window (#5401). The
// header and what an empty
// page says are the kit's (AppPageHeader, AppEmpty), in the UI's font as in the other apps; only an article's own text
// is set in Newsreader.
FocusScope {
    id: front
    required property QtObject c
    required property QtObject t
    required property var app
    property string title: ""
    property string subtitle: ""
    property var stories: []
    property int current: 0                 // the keyboard's story, an index into stories
    property string emptyTitle: ""          // what shows when there are no stories
    property string empty: ""
    property bool offerAdd: false           // no feeds yet: Add a feed under it
    property bool listMode: false
    signal open(int index)
    signal menu(int index, Item item, point pos)    // a right click on a story: at pos in item (StoryMenu.qml)
    signal modePicked(bool list)
    signal addFeed()

    // The list beside the story from this width (the window's 720 without the sidebar); narrower, the list alone and a
    // story in the whole window, a turn each. The list as wide as Inbox's, a little wider for the pictures
    readonly property int splitMin: 640
    readonly property bool split: listMode && width >= splitMin
    readonly property real listW: Math.round(Math.max(300, Math.min(460, width * 0.34)))
    readonly property alias preview: previewView

    // The page's grid: 4 × 3 cells in a wide window, 2 × 3 in a narrow one, and past a cell's biggest size more columns
    // (two at a time) and rows rather than bigger cards, whose pictures and text would stretch into empty room (#5419)
    readonly property int maxCellW: 440
    readonly property int maxCellH: 320
    readonly property int gap: 18
    readonly property int sideMargin: width >= 880 ? 40 : 24
    readonly property real gridW: width - 2 * sideMargin
    readonly property real gridH: pager.height
    // A low window (#5583): three rows would be under this high each, a side card's feed name and headline cut short,
    // so its pages are two rows of stories side by side (FrontLayout.SHORT); a big window's grid stays as it was
    readonly property int lowCellH: 130
    readonly property bool low: (gridH - 2 * gap) / 3 < lowCellH
    readonly property int cols: width < 880 ? 2 : 2 * Math.max(2, Math.ceil((gridW + gap) / (maxCellW + gap) / 2))
    readonly property int rows: low ? 2 : Math.max(3, Math.ceil((gridH + gap) / (maxCellH + gap)))
    readonly property real cellW: (gridW - (cols - 1) * gap) / cols
    readonly property real cellH: (gridH - (rows - 1) * gap) / rows
    property var pages: []
    readonly property int page: pager.currentIndex

    // The keyboard's story by its id: when new stories come (a fetch ranks New again) stories[current] is already
    // another one, so the id is kept from before
    property string currentId: ""
    function relayout() {
        const keep = currentId
        storyList.still = true          // new pages move the pick for a moment, which isn't the user moving it
        pages = Layout.pages(stories, cols, cellW / Math.max(1, cellH), rows)
        const i = keep ? stories.findIndex(s => s.id === keep) : -1
        current = i >= 0 ? i : 0
        currentId = stories[current] ? stories[current].id : ""
        if (split) previewTimer.restart()       // current may be the same index with another story at it
        pager.positionViewAtIndex(Layout.pageOf(pages, current), ListView.Beginning)
        pager.currentIndex = Layout.pageOf(pages, current)
        storyList.still = false
        // The list keeps its rows where they were (StoryList); the keyboard's story stays in sight if it was
        if (listMode && (storyList.saw || !listLaid)) storyList.positionViewAtIndex(current, ListView.Contain)
        listLaid = listMode
        storyList.again()
    }
    property bool listLaid: false           // false as the pages turn to the list, which then starts at their story
    // Where it was before Reader went (ReaderPlace.qml): the keyboard's story, or the one now at its row; the list's
    // scroll and the pane's
    function listTop() { return listMode ? storyList.place() : null }
    function resume(id, row, top, pane) {
        const i = stories.findIndex(s => s.id === id)
        storyList.still = true
        current = i >= 0 ? i : Math.max(0, Math.min(row, stories.length - 1))
        storyList.still = false
        currentId = stories[current] ? stories[current].id : ""
        if (listMode && top) { listLaid = true; storyList.resume(top) }
        previewView.resume = pane || null
    }
    // Once things have settled: new stories, the window's size (how many columns and rows, and the cells' shape, which
    // decides a little which picture fits where)
    onStoriesChanged: relayoutTimer.restart()
    onColsChanged: relayoutTimer.restart()
    onRowsChanged: relayoutTimer.restart()
    onCellHChanged: relayoutTimer.restart()
    onCellWChanged: relayoutTimer.restart()
    onListModeChanged: relayoutTimer.restart()      // back to the pages: the one with the list's story
    Timer { id: relayoutTimer; interval: 60; onTriggered: front.relayout() }

    // The pane follows the keyboard's story once it rests a moment: a held j reads (and marks) only where it stops
    onCurrentChanged: {
        if (!storyList.still) storyList.held = null         // moved by the user, not by a relayout
        currentId = stories[current] ? stories[current].id : ""
        if (split) previewTimer.restart()
    }
    onSplitChanged: if (split) previewTimer.restart()
    onVisibleChanged: if (split && visible) previewTimer.restart()
    onActiveFocusChanged: if (split && activeFocus) previewTimer.restart()
    Timer {
        id: previewTimer
        interval: 180
        onTriggered: {
            const st = front.stories[front.current]
            if (!st || !front.split || !front.visible) return
            // The same story still loading: the full view may have asked for another meanwhile, and the store keeps
            // only the last request (Store.article), so it is asked again
            if (previewView.story.id !== st.id) previewView.show(st)
            else if (previewView.loading) front.app.store.article(st.id)
            // Going through the sidebar's feeds with the keys shows each one's first story; it is read only once the
            // keys come to the list (#5664), and not under a panel opened meanwhile (which turns the page off)
            if (!front.app.sideKeyed && front.enabled) front.app.markRead(st, false)
        }
    }

    function turn(d) {
        if (listMode) { step(d * storyList.perPage); return }
        const p = Math.max(0, Math.min(pages.length - 1, page + d))
        pager.currentIndex = p
        if (pages[p] && Layout.pageOf(pages, current) !== p) current = pages[p].slots[0].story
    }
    // The arrows and h j k l: the story that is that way on the page (FrontLayout.neighbour); from the page's right edge
    // → goes on to the next page, coming in at its left edge in the same rows (← the other way), and ↓ from its bottom
    // row to the next one's top row, in the same columns (↑ the other way, #6102). stay: not off the page. In the list,
    // ↑ ↓ the row before or after. False when there is nothing that way: ← on the first page's left edge, or anywhere in
    // the list, goes to the sidebar (#5664, FrontKeys.qml)
    function move(dir, stay) {
        if (listMode) { if (dir === "up" || dir === "down") { step(dir === "down" ? 1 : -1); return true } return false }
        const slots = (pages[page] || { slots: [] }).slots
        if (!Layout.slotOf(slots, current)) { if (slots.length) current = pageOrder(page)[0]; return slots.length > 0 }
        const n = Layout.neighbour(slots, current, dir)
        if (n >= 0) { current = n; return true }
        const d = dir === "right" || dir === "down" ? 1 : -1
        if (stay || !pages[page + d]) return false
        const from = Layout.slotOf(slots, current)
        pager.currentIndex = page + d
        current = Layout.edge(pages[page].slots, { right: "left", left: "right", down: "top", up: "bottom" }[dir], from)
        return true
    }
    // The list's row before or after
    function step(d) { current = Math.max(0, Math.min(stories.length - 1, current + d)) }
    // A page's stories in reading order: the first is the keyboard's when the page is turned to
    function pageOrder(p) { return Layout.order((pages[p] || { slots: [] }).slots) }
    // The keys to the pane beside the list, to scroll the story there; narrower, the story opens in the window
    function enter() {
        if (!stories.length) return
        if (split && previewView.visible) previewView.forceActiveFocus(); else open(current)
    }
    // The keys back to the list or the page: the pane given up first, as the scope would hand them on to it again
    function takeKeys() {
        previewView.focus = false
        front.forceActiveFocus()
    }
    // A source picked: its top, not a story of the one before that it has too
    function first() {
        current = 0
        currentId = stories.length ? stories[0].id : ""
        if (split) previewTimer.restart()
        storyList.held = null
        if (listMode) { storyList.positionViewAtBeginning(); return }
        pager.currentIndex = 0; if (pages.length) current = pageOrder(0)[0]
    }

    function last() {
        if (listMode) { if (stories.length) step(stories.length); return }
        if (!pages.length) return
        pager.currentIndex = pages.length - 1
        current = pageOrder(pages.length - 1).slice(-1)[0]
    }

    // Where the stories start: level with the sidebar's first row, on the kit's line for it, which moves with the
    // window's size (#5908); lower only under a header with a second line (why a feed didn't load)
    readonly property real contentTop: Math.max(c.rowsTop, header.height + 12)

    // The header: the source's name, and under it why a feed didn't load; at its right the page or the list
    AppPageHeader {
        id: header
        width: front.split ? front.listW : front.width
        indent: front.sideMargin
        c: front.c
        title: front.title
        subtitle: front.subtitle
        subtitleShort: true
        subtitleRoom: false
        OfflineMark { c: front.c; visible: front.app.store.offline }
        AppSegments {
            c: front.c; compact: true; large: true; tipAlign: "right"
            options: [{ label: "Front page", glyph: "layout-dashboard", tip: "Front page", keys: "⇧F" },
                      { label: "List", glyph: "list", tip: "List", keys: "⇧L" }]
            current: front.listMode ? 1 : 0
            onPicked: i => front.modePicked(i === 1)
        }
    }

    StoryList {
        id: storyList
        visible: front.listMode
        // The rows' text where the header's is, their dot in the margin before it (as Inbox's)
        x: front.sideMargin - front.c.rowPad - front.c.dotPad
        y: front.contentTop
        width: header.width - 2 * front.sideMargin + 2 * front.c.rowPad + front.c.dotPad
        height: front.height - y - 12
        c: front.c; app: front.app
        stories: front.stories
        current: front.current; currentId: front.currentId
        active: front.activeFocus && !previewView.activeFocus
        split: front.split
        onOpen: i => { front.current = i; front.open(i) }
        onPick: i => { front.current = i; front.takeKeys() }
        onMenu: (i, item, pos) => { front.current = i; front.menu(i, item, pos) }
    }

    // The story beside the list, its own toolbar at the window's top; a line between them as Inbox has
    Rectangle { visible: front.split; x: front.listW; width: 1; height: front.height; color: c.divider }
    ArticleView {
        id: previewView
        visible: front.split && front.stories.length > 0
        x: front.listW + 1
        width: front.width - x
        height: front.height
        c: front.c; t: front.t; app: front.app
        preview: true
        onExpand: front.open(front.current)
        // → from the list brings the keys here to scroll it; ←, Esc or h back to the list
        onBack: front.takeKeys()
        // Hidden (⇧F, a narrower window, a source without stories) it would keep the keys, and scroll what no one sees
        onVisibleChanged: if (!visible && focus) front.takeKeys()
        onNext: d => { front.step(d) }
    }

    ListView {
        id: pager
        visible: !front.listMode
        x: front.sideMargin
        y: front.contentTop
        width: front.gridW
        height: front.height - y - 44
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        highlightMoveDuration: 320
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        model: front.pages.length
        spacing: front.sideMargin * 2
        cacheBuffer: Math.max(0, width)
        // A page turned by a dot or a drag: the keyboard's story on it, so Enter, s and a act on what shows
        onCurrentIndexChanged: {
            const p = front.pages[currentIndex]
            if (p && p.slots.length && !Layout.slotOf(p.slots, front.current)) front.current = front.pageOrder(currentIndex)[0]
        }
        // Its cards made once the turn rests (TurnPage.qml, #5535)
        delegate: TurnPage {
            id: pageItem
            listView: pager
            width: pager.width
            height: pager.height
            sourceComponent: Item {
                Repeater {
                    model: (front.pages[pageItem.index] || { slots: [] }).slots
                    delegate: StoryCard {
                        id: storyCard
                        required property var modelData
                        x: modelData.x * (front.cellW + front.gap)
                        y: modelData.y * (front.cellH + front.gap)
                        width: modelData.w * front.cellW + (modelData.w - 1) * front.gap
                        height: modelData.h * front.cellH + (modelData.h - 1) * front.gap
                        c: front.c; t: front.t; app: front.app
                        story: front.stories[modelData.story] || ({})
                        kind: modelData.style
                        cells: modelData.w * modelData.h
                        tall: modelData.h > modelData.w
                        current: modelData.story === front.current && front.activeFocus
                        onOpen: { front.current = modelData.story; front.open(modelData.story) }
                        onMenu: pos => { front.current = modelData.story; front.menu(modelData.story, storyCard, pos) }
                    }
                }
            }
        }
        // Two fingers sideways on the touchpad turn the page, and so does the wheel (PageSwipe.qml)
        PageSwipe {
            listView: pager
            onTurn: d => front.turn(d)
        }
    }

    // Where we are: a dot a page (a count past twenty)
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 18
        spacing: 8
        visible: !front.listMode && front.pages.length > 1 && front.pages.length <= 20
        Repeater {
            model: front.pages.length
            delegate: Rectangle {
                required property int index
                width: 6; height: 6; radius: 3
                color: index === front.page ? c.primary : c.line
                TapHandler { onTapped: pager.currentIndex = index }
            }
        }
    }
    Text {
        visible: !front.listMode && front.pages.length > 20
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 14
        text: (front.page + 1) + " / " + front.pages.length
        font.family: c.font; font.pixelSize: Theme.size.caption; color: c.faint
    }

    Column {
        visible: front.stories.length === 0 && (front.empty !== "" || front.emptyTitle !== "")
        anchors.centerIn: pager
        spacing: 20
        AppEmpty { c: front.c; room: pager.width; title: front.emptyTitle; text: front.empty }
        AppButton {
            visible: front.offerAdd
            anchors.horizontalCenter: parent.horizontalCenter
            c: front.c; large: true; strong: true; glyph: "plus"; label: "Add a feed"; cap: "⌘V"
            onClicked: front.addFeed()
        }
    }
}
