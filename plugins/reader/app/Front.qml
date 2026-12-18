import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "FrontLayout.js" as Layout

// The front page of a source (New, Saved, a feed): its stories laid out a page at a time (FrontLayout.js), turned left
// and right like a magazine's. The keyboard's story (current) has a frame while the keys are in use; ← → turn the page.
FocusScope {
    id: front
    required property QtObject c
    required property QtObject t
    required property var app
    property string title: ""
    property string subtitle: ""
    property var stories: []
    property int current: 0                 // the keyboard's story, an index into stories
    property string empty: ""               // what shows when there are no stories
    signal open(int index)

    readonly property int cols: width >= 880 ? 4 : 2
    readonly property int gap: 18
    readonly property int sideMargin: width >= 880 ? 40 : 24
    readonly property real gridW: width - 2 * sideMargin
    readonly property real gridH: pager.height
    readonly property real cellW: (gridW - (cols - 1) * gap) / cols
    readonly property real cellH: (gridH - 2 * gap) / 3
    property var pages: []
    readonly property int page: pager.currentIndex

    function relayout() {
        const keep = stories[current] ? stories[current].id : ""
        pages = Layout.pages(stories, cols, cellW / Math.max(1, cellH))
        const i = keep ? stories.findIndex(s => s.id === keep) : -1
        current = i >= 0 ? i : 0
        pager.positionViewAtIndex(Layout.pageOf(pages, current), ListView.Beginning)
        pager.currentIndex = Layout.pageOf(pages, current)
    }
    // Once things have settled: new stories, the window's size (two columns or four, and the cells' shape, which
    // decides a little which picture fits where)
    onStoriesChanged: relayoutTimer.restart()
    onColsChanged: relayoutTimer.restart()
    onCellHChanged: relayoutTimer.restart()
    onCellWChanged: relayoutTimer.restart()
    Timer { id: relayoutTimer; interval: 60; onTriggered: front.relayout() }

    function turn(d) {
        const p = Math.max(0, Math.min(pages.length - 1, page + d))
        pager.currentIndex = p
        if (pages[p] && Layout.pageOf(pages, current) !== p) current = pages[p].slots[0].story
    }
    // j k / ↑ ↓: the stories in their order on the page, then on to the next page
    function step(d) {
        const slots = (pages[page] || { slots: [] }).slots.slice().sort((a, b) => a.x - b.x || a.y - b.y)
        const order = slots.map(s => s.story)
        const i = order.indexOf(current)
        if (i < 0) { if (order.length) current = order[0]; return }
        if (i + d >= order.length) { if (page < pages.length - 1) { turn(1); const n = pageOrder(page); current = n[0] } }
        else if (i + d < 0) { if (page > 0) { turn(-1); const n = pageOrder(page); current = n[n.length - 1] } }
        else current = order[i + d]
    }
    function pageOrder(p) { return (pages[p] || { slots: [] }).slots.slice().sort((a, b) => a.x - b.x || a.y - b.y).map(s => s.story) }
    function first() { pager.currentIndex = 0; if (pages.length) current = pageOrder(0)[0] }

    // The header: the source's name in the headline face, and under it the date or what it holds
    Column {
        id: header
        x: front.sideMargin; y: 22
        width: front.gridW
        spacing: 2
        Text {
            textFormat: Text.PlainText
            width: parent.width - 120; elide: Text.ElideRight
            text: front.title
            font.family: front.t.display; font.pixelSize: 34; font.weight: Font.Medium
            color: c.title
        }
        Text {
            textFormat: Text.PlainText
            text: front.subtitle.toUpperCase()
            font.family: c.font; font.pixelSize: Theme.size.caption; font.letterSpacing: 1.4
            color: c.faint
        }
    }
    Rectangle { x: front.sideMargin; y: header.y + header.height + 14; width: front.gridW; height: 1; color: c.divider }

    ListView {
        id: pager
        x: front.sideMargin
        y: header.y + header.height + 32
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
        delegate: Item {
            id: pageItem
            required property int index
            width: pager.width
            height: pager.height
            Repeater {
                model: (front.pages[pageItem.index] || { slots: [] }).slots
                delegate: StoryCard {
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
                }
            }
        }
        // A sideways swipe on the touchpad turns the page, and so does the wheel; one turn a swipe (the touchpad sends a
        // stream of small steps, and then a glide)
        WheelHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            property real acc: 0
            onWheel: e => {
                if (cool.running) { cool.restart(); return }
                acc += Math.abs(e.angleDelta.x) > Math.abs(e.angleDelta.y) ? -e.angleDelta.x : -e.angleDelta.y
                if (Math.abs(acc) >= 120) { front.turn(acc > 0 ? 1 : -1); acc = 0; cool.restart() }
            }
        }
        Timer { id: cool; interval: 280 }
    }

    // Where we are: a dot a page (a count past twenty)
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 18
        spacing: 8
        visible: front.pages.length > 1 && front.pages.length <= 20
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
        visible: front.pages.length > 20
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 14
        text: (front.page + 1) + " / " + front.pages.length
        font.family: c.font; font.pixelSize: Theme.size.caption; color: c.faint
    }

    Text {
        visible: front.stories.length === 0 && front.empty !== ""
        anchors.centerIn: pager
        width: Math.min(460, pager.width)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: front.empty
        font.family: front.t.display; font.pixelSize: 24; lineHeight: 1.15
        color: c.dim
    }
}
