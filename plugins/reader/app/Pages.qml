import QtQuick
import qs
import "Paginate.js" as Pager
import "Flow.js" as Flow

// Text set in pages and turned like a magazine's: the columns (side by side in a wide window, one in a narrow one),
// the turn with a swipe, the wheel or a click in the margin, and a line under them that fills as the text goes on.
// The blocks (lib/article.py's) are measured here at the column's width and Paginate.js cuts them into pages on the
// body's line grid; ArticlePage.qml shows one. An article (ArticleView.qml) and a book's part (BookView.qml) use it,
// each with its own opening above the first page's columns (hero).
Item {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    property var story: null                // the article's, for its text's Copy Link (SelectArea); a book has none

    property var blocks: []
    property bool loading: false
    property Component hero: null           // over the first page's columns; its height is measured
    // An article's picture, down the left of the first page when there is room for it and two columns beside it, which
    // the opening then heads (#5663); the pages after it have three columns, as wide as those two
    property Component picture: null
    property real imageMax: 0.6             // a picture's height at most, of a page's
    property bool dropCaps: true
    property bool oneColumn: false          // one column, in the middle, whatever the width (a book's cover)
    property bool hasBefore: false          // a part before this one (a book's): the margin turns to it
    property bool hasAfter: false
    property string footerText: pages.length > 1 ? (page + 1) + " / " + pages.length : ""
    property real progress: pages.length > 1 ? (page + 1) / pages.length : 1
    // The line and the page under the text; an article of one page has nowhere to go, and a full line under it read
    // as a stray rule (#5408). Its room stays: a page more or less mustn't change the height the text is paginated in
    property bool footer: true
    // Room left empty between the text's last line and the line under it: a book's page ends two lines higher, so its
    // text doesn't run down onto the line (#5463). Pagination counts it, as the page is that much shorter
    property real bottomRoom: 0
    signal ranOut(int d)                    // turned past the first or the last page
    signal turned()                         // the reader turned (not a new pagination)

    property var pages: []
    readonly property int page: list.currentIndex
    property var held: null
    property bool repaging: false
    onPageChanged: if (!repaging) { held = null; turned() }

    function turn(d) {
        if (page + d < 0 || page + d >= pages.length) { ranOut(d); return }
        list.currentIndex = page + d
    }
    function goTo(p) { list.currentIndex = Math.max(0, Math.min(pages.length - 1, p)) }
    // The line the page opens with: where a book was left, and where a new text size takes the reader back to
    function anchor() {
        const cur = pages[page]
        if (cur) for (const col of cur.cols) if (col.length) return { b: col[0].b, start: col[0].start }
        return null
    }
    // New blocks open at this line once they are paginated: { b, start } from anchor(), { end: true } on their last
    // page, nothing on their first
    function openAt(a) { held = a || { top: true } }

    // The geometry: a spread of two columns when there is room for two of a good measure, else one
    readonly property int footerH: 46
    readonly property int sideMargin: width >= 1000 ? 64 : 32
    readonly property real inner: width - 2 * sideMargin
    readonly property int colGap: 52
    readonly property real third: Math.floor(Math.min(540, (inner - 2 * colGap) / 3))
    // A third too narrow for the text size (some 32 letters a line) keeps the picture on top
    readonly property bool beside: !!picture && !oneColumn && inner >= 1100 && third >= 14 * t.body
    readonly property int perPage: beside ? 3 : inner >= 860 && !oneColumn ? 2 : 1
    readonly property real colW: beside ? third : Math.floor(perPage === 2 ? Math.min(540, (inner - colGap) / 2) : Math.min(inner, 680))
    readonly property real spreadW: perPage * colW + (perPage - 1) * colGap
    readonly property real heroX: beside ? colW + colGap : 0        // in the spread: where the opening and its text start
    readonly property real spreadX: Math.round((width - spreadW) / 2)
    readonly property real pageH: height - footerH - bottomRoom
    readonly property int unit: t.bodyLine
    readonly property real heroH: hero ? Pager.snap(heroMeasure.height, unit) : 0

    // The drop cap: the first paragraph's first letter, when the text opens with a paragraph of a few lines
    readonly property int capBlock: {
        if (!dropCaps || loading) return -1
        const i = blocks.findIndex(b => b.t !== "img")
        return i >= 0 && blocks[i].t === "p" && /^[A-Za-zÀ-ÿ0-9"“‘']/.test(blocks[i].h) && blocks[i].h.length > 200 ? i : -1
    }
    // The room it takes beside the text: its ink and the gap after it (DropCap.qml sizes it), measured out of sight
    DropCap { id: capMeasure; visible: false; t: view.t; letter: view.capBlock >= 0 ? view.blocks[view.capBlock].h.charAt(0) : "" }
    readonly property real capWidth: capBlock >= 0 ? capMeasure.room : 0
    // What goes beside the cap when its paragraph is shorter (Flow.capFlow), from its lines as measured: set while
    // paginating, and only when it changes, as the paragraph beside it is measured again with it
    property var capFlow: ({ pad: 0, wrap: -1, lines: 0 })
    function capRoom(i) { return i === capFlow.wrap ? capFlow.lines : 0 }
    function indented(i) { return Flow.indented(blocks, i, capBlock) }
    function before(i) { return Flow.before(blocks, i, unit) }

    // Measured at the column's width, out of sight: the opening and every block's lines
    Item {
        opacity: 0
        enabled: false
        z: -1
        Loader {
            id: heroMeasure
            width: view.spreadW - view.heroX
            sourceComponent: view.hero
            onHeightChanged: view.schedule()
        }
        Repeater {
            id: measures
            model: view.blocks
            delegate: BlockText {
                required property var modelData
                required property int index
                width: view.colW
                block: modelData.t === "img" ? null : modelData
                t: view.t; c: view.c
                dropCap: index === view.capBlock
                indent: view.indented(index)
                capWidth: view.capWidth
                capRoom: view.capRoom(index)
                sel: modelData.t === "img" ? null : view.sel
                key: index
                measure: true
                onLinesChanged: view.schedule()
            }
        }
    }
    function schedule() { pageTimer.restart() }
    Timer { id: pageTimer; interval: 30; onTriggered: view.paginate() }
    onColWChanged: schedule()
    onPageHChanged: schedule()
    onBesideChanged: schedule()
    onBlocksChanged: { sel.deselect(); schedule() }
    onCapBlockChanged: schedule()
    Connections { target: view.t; function onScaleChanged() { view.schedule() } }

    function paginate() {
        if (colW <= 0 || pageH <= 0) return
        // Where we were: the line the page opened with, so a new text size or window keeps it in sight. The measurers
        // settle over a few frames, so one change brings several paginations: the first anchor holds until the reader
        // turns the page, or each pass would drift a few lines back
        const at = held || anchor()
        held = at
        const cm = capBlock >= 0 ? measures.itemAt(capBlock) : null
        const flow = Flow.capFlow(blocks, capBlock, cm ? cm.lines : 0)
        if (JSON.stringify(flow) !== JSON.stringify(capFlow)) capFlow = flow
        const spec = []
        for (let i = 0; i < blocks.length; i++) {
            const b = blocks[i]
            if (b.t === "img") {
                const w = b.iw || 4, h = b.ih || 3
                const imgH = Math.min(pageH * imageMax, colW * h / w)
                const capLines = b.cap ? Math.min(3, Math.ceil(b.cap.length * 7.3 / colW)) : 0
                spec.push({ split: false, float: true, height: Pager.snap(imgH + (capLines ? 8 + capLines * t.captionLine : 0) + unit * 0.5, unit), before: before(i) })
                continue
            }
            const m = measures.itemAt(i)
            let lines = m ? m.lines : 1
            if (i === capBlock) lines = Math.max(lines, flow.pad)
            if (i === flow.wrap) lines = Math.max(lines, flow.lines)
            if (b.t === "h") spec.push({ split: false, lines: lines, height: Flow.headH(lines * t.subLine, unit), before: before(i), keepNext: true })
            else spec.push({ split: true, lines: lines, lineH: m ? m.lineH : unit, before: before(i),
                             keep: i === capBlock ? Flow.CAP_LINES : 0, stay: i === flow.wrap ? flow.lines : 0 })
        }
        const first = Math.floor((pageH - heroH) / unit) * unit
        const all = Math.floor(pageH / unit) * unit
        repaging = true   // a new model resets currentIndex: not the reader turning
        let got = Pager.paginate(spec, perPage, first, all, unit, beside ? perPage - 1 : perPage)
        if (!got.length) got = [{ cols: [] }]       // an opening alone (a part's title page) is a page too
        pages = got
        let to = 0
        if (at && at.end) to = pages.length - 1
        else if (at)
            for (let p = 0; p < pages.length && !to; p++)
                for (const col of pages[p].cols)
                    if (col.some(x => x.b === at.b && at.start >= x.start && at.start < x.start + Math.max(1, x.n))) { to = p; break }
        list.currentIndex = to
        list.positionViewAtIndex(to, ListView.Beginning)
        repaging = false
    }

    ListView {
        id: list
        width: parent.width
        height: view.pageH
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        highlightMoveDuration: 300
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        model: view.pages.length
        cacheBuffer: Math.max(0, width)
        // Its text set once the turn rests (TurnPage.qml, #5535)
        delegate: TurnPage {
            id: turnPage
            listView: list
            width: list.width
            height: list.height
            sourceComponent: ArticlePage {
                index: turnPage.index
                view: list.parent       // these pages (in here "view" would name the page's own property)
            }
        }
        // Two fingers sideways on the touchpad turn the page, and so does the wheel (PageSwipe.qml)
        PageSwipe {
            listView: list
            onTurn: d => view.turn(d)
        }
    }

    // The mouse selects the text (#5411), over the spread only: the margins are the turn's. A selection runs over one
    // page's columns; a drag doesn't turn the page on (the margin's click does, and the selection stays)
    readonly property TextSelect sel: TextSelect { app: view.app }
    readonly property alias selectArea: area
    SelectArea {
        id: area
        x: view.spreadX; width: view.spreadW
        height: view.pageH
        sel: view.sel; c: view.c; app: view.app
        story: view.story
    }

    // The margins turn the page too: a click beside the text, with a chevron under the pointer
    Repeater {
        model: [-1, 1]
        delegate: Item {
            required property int modelData
            x: modelData < 0 ? 0 : view.spreadX + view.spreadW
            width: view.spreadX; height: view.height - view.footerH     // down to the line, under a book's bottomRoom too
            visible: modelData < 0 ? view.page > 0 || view.hasBefore : view.page < view.pages.length - 1 || view.hasAfter
            HoverHandler { id: edge; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: view.turn(parent.modelData) }
            Text {
                anchors.centerIn: parent
                visible: edge.hovered
                text: Icons.g(parent.modelData < 0 ? "chevron-left" : "chevron-right"); font.family: Icons.family; font.pixelSize: 26
                color: c.dim
            }
        }
    }

    // Where we are: a line that fills as the text goes on, and the page
    Item {
        visible: view.footer
        y: parent.height - view.footerH
        width: parent.width; height: view.footerH
        Rectangle {
            x: view.spreadX; y: 10; width: view.spreadW; height: 2; radius: 1; color: c.line
            Rectangle {
                width: parent.width * Math.max(0, Math.min(1, view.progress))
                height: 2; radius: 1; color: c.primary
                Behavior on width { NumberAnimation { duration: 250 } }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 22
            text: view.footerText
            font.family: c.font; font.pixelSize: Theme.size.caption; color: c.faint
        }
    }
}
