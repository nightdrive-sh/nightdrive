import QtQuick
import qs
import qs.kit
import "Paginate.js" as Pager

// An article read like a magazine: the text in columns (two side by side in a wide window, one in a narrow one), turned
// a page at a time with ← → or a swipe instead of scrolled. Its blocks are measured here, at the column's width, and
// Paginate.js cuts them into pages on the body's line grid; ArticlePage.qml shows a page.
FocusScope {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    signal back()

    property var story: ({})
    property var blocks: []
    property bool loading: false
    property string error: ""
    property var pages: []
    readonly property int page: list.currentIndex
    property var held: null
    property bool repaging: false
    onPageChanged: if (!repaging) held = null

    function show(st) {
        story = st
        error = ""
        // The feed's summary at once, the text when lib/reader.py has it (often at once too: the fetch kept it)
        blocks = withHero(st.summary ? [{ t: "p", h: esc(st.summary) }] : [])
        loading = true
        list.currentIndex = 0
        list.positionViewAtBeginning()
        app.store.article(st.id)
    }
    // A portrait picture cut to a strip across the top would lose what it shows: it goes in the column instead, after
    // the first paragraph, as tall as a column lets it be
    readonly property bool portrait: !!(story.image && story.image.w && story.image.h > story.image.w * 0.95)
    function withHero(list) {
        if (!portrait) return list
        const i = list.findIndex(b => b.t === "p")
        const pic = { t: "img", path: story.image.path, iw: story.image.w, ih: story.image.h, cap: "" }
        return list.slice(0, i + 1).concat([pic], list.slice(i + 1))
    }
    function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    Connections {
        target: view.app.store
        function onArticleLoaded(id, data) {
            if (id !== view.story.id) return
            view.loading = false
            view.error = data.error || ""
            if (data.blocks && data.blocks.length) view.blocks = view.withHero(data.blocks)
        }
    }
    function turn(d) { list.currentIndex = Math.max(0, Math.min(pages.length - 1, page + d)) }

    // The geometry: a spread of two columns when there is room for two of a good measure, else one
    readonly property int toolbarH: 58
    readonly property int footerH: 46
    readonly property int sideMargin: width >= 1000 ? 64 : 32
    readonly property real inner: width - 2 * sideMargin
    readonly property int perPage: inner >= 860 ? 2 : 1
    readonly property int colGap: 52
    readonly property real colW: Math.floor(perPage === 2 ? Math.min(540, (inner - colGap) / 2) : Math.min(inner, 680))
    readonly property real spreadW: perPage === 2 ? 2 * colW + colGap : colW
    readonly property real spreadX: Math.round((width - spreadW) / 2)
    readonly property real pageH: height - toolbarH - footerH
    readonly property int unit: t.bodyLine
    readonly property real heroH: Pager.snap(heroMeasure.height, unit)
    readonly property int minutes: Math.max(1, Math.round((story.words || wordsHere) / 230))
    readonly property int wordsHere: blocks.reduce((n, b) => n + (b.t !== "img" && b.h ? b.h.replace(/<[^>]+>/g, " ").split(/\s+/).length : 0), 0)
    // The standfirst only when it says something the text doesn't open with
    readonly property bool standfirst: {
        const s = (story.summary || "").replace(/\W+/g, "").toLowerCase().slice(0, 60)
        const first = blocks.find(b => b.t === "p")
        const f = first ? first.h.replace(/<[^>]+>/g, "").replace(/\W+/g, "").toLowerCase().slice(0, 200) : ""
        return s.length > 20 && f.indexOf(s) < 0 && !loading
    }
    // The drop cap: the first paragraph's first letter, when the text opens with a paragraph of a few lines
    readonly property int capBlock: {
        const i = blocks.findIndex(b => b.t !== "img")
        return i >= 0 && blocks[i].t === "p" && /^[A-Za-zÀ-ÿ0-9"“‘']/.test(blocks[i].h) && blocks[i].h.length > 200 && !loading ? i : -1
    }
    // Its size: its capital as high as two lines and a capital of the text (the letters' own heights, measured)
    TextMetrics { id: bodyCap; font.family: view.t.text; font.pixelSize: view.t.body; text: "H" }
    TextMetrics { id: displayCap; font.family: view.t.display; font.pixelSize: 100; font.weight: Font.Medium; text: "H" }
    readonly property int capSize: displayCap.tightBoundingRect.height > 0
        ? Math.round((2 * unit + bodyCap.tightBoundingRect.height) / displayCap.tightBoundingRect.height * 100) : unit * 3
    TextMetrics { id: capMetrics; font.family: view.t.display; font.pixelSize: view.capSize; font.weight: Font.Medium; text: view.capBlock >= 0 ? view.blocks[view.capBlock].h.charAt(0) : "" }
    readonly property real capWidth: capBlock >= 0 ? Math.ceil(capMetrics.advanceWidth) + 10 : 0
    // The block before, past pictures: a picture may float to the next column (Paginate.js), so the text runs on
    // as if it weren't there
    function prevKind(i) {
        let j = i - 1
        while (j >= 0 && blocks[j].t === "img") j--
        return j >= 0 ? blocks[j].t : ""
    }
    function indented(i) { return i > 0 && blocks[i].t === "p" && prevKind(i) === "p" && i !== capBlock }
    function before(i) {
        const k = blocks[i].t, prev = prevKind(i)
        if (k === "h" || k === "q" || k === "img" || k === "pre") return unit
        if (prev === "q" || prev === "pre") return unit
        if ((k === "li") !== (prev === "li")) return unit
        return 0
    }

    // Measured at the column's width, out of sight: the hero and every block's lines
    Item {
        opacity: 0
        enabled: false
        z: -1
        ArticleHero {
            id: heroMeasure
            width: view.spreadW
            c: view.c; t: view.t; app: view.app
            story: view.story; pageH: view.pageH; showStandfirst: view.standfirst; minutes: view.minutes
            showImage: !view.portrait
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
                onLineCountChanged: view.schedule()
            }
        }
    }
    function schedule() { pageTimer.restart() }
    Timer { id: pageTimer; interval: 30; onTriggered: view.paginate() }
    onColWChanged: schedule()
    onPageHChanged: schedule()
    onBlocksChanged: { held = null; schedule() }
    onCapBlockChanged: schedule()
    Connections { target: view.t; function onScaleChanged() { view.schedule() } }

    function paginate() {
        if (colW <= 0 || pageH <= 0) return
        // Where we were: the line the page opened with, so a new text size or window keeps it in sight
        // The measurers settle over a few frames, so one change brings several paginations: keep the first
        // anchor until the reader turns the page, or each pass would drift a few lines back
        const cur = pages[page]
        let anchor = held
        if (!anchor && cur) for (const col of cur.cols) if (!anchor && col.length) anchor = col[0]
        held = anchor
        const spec = []
        for (let i = 0; i < blocks.length; i++) {
            const b = blocks[i]
            if (b.t === "img") {
                const w = b.iw || 4, h = b.ih || 3
                const imgH = Math.min(pageH * 0.6, colW * h / w)
                const capLines = b.cap ? Math.min(3, Math.ceil(b.cap.length * 7.3 / colW)) : 0
                spec.push({ split: false, float: true, height: Pager.snap(imgH + (capLines ? 8 + capLines * t.captionLine : 0) + unit * 0.5, unit), before: before(i) })
                continue
            }
            const m = measures.itemAt(i)
            const lines = m ? Math.max(1, m.lineCount) : 1
            if (b.t === "h") spec.push({ split: false, lines: lines, height: Pager.snap(lines * t.subLine + unit * 0.35, unit), before: before(i), keepNext: true })
            else spec.push({ split: true, lines: lines, lineH: m ? m.lineH : unit, before: before(i) })
        }
        const first = Math.floor((pageH - heroH) / unit) * unit
        const all = Math.floor(pageH / unit) * unit
        repaging = true   // a new model resets currentIndex: not the reader turning
        pages = Pager.paginate(spec, perPage, first, all, unit)
        let to = 0
        if (anchor)
            for (let p = 0; p < pages.length && !to; p++)
                for (const col of pages[p].cols)
                    if (col.some(x => x.b === anchor.b && anchor.start >= x.start && anchor.start < x.start + Math.max(1, x.n))) { to = p; break }
        list.currentIndex = to
        list.positionViewAtIndex(to, ListView.Beginning)
        repaging = false
    }

    // The toolbar: back, the feed, and on the right save and open in the browser
    Item {
        id: toolbar
        width: parent.width; height: view.toolbarH
        AppIconButton {
            id: backButton
            x: 20; anchors.verticalCenter: parent.verticalCenter
            c: view.c; glyph: "arrow-left"; glyphSize: 16; tip: "Back"; keys: "Esc"
            onClicked: view.back()
        }
        Text {
            anchors.left: backButton.right; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
            anchors.right: tools.left; anchors.rightMargin: 12
            textFormat: Text.PlainText; elide: Text.ElideRight
            text: view.app.feedName(view.story.feed) + (view.loading ? "   ·   loading the article…"
                  : view.error ? "   ·   the article's page didn't open (" + view.error + "): the feed's summary" : "")
            font.family: c.font; font.pixelSize: 12; color: c.dim
        }
        Row {
            id: tools
            anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            AppIconButton { c: view.c; glyph: "a-large-small"; glyphSize: 15; tip: "Text size"; keys: "⌘+  ⌘−"; tipAlign: "right"; onClicked: view.app.textSize(view.t.scale >= 1.38 ? -9 : 1) }
            AppIconButton { c: view.c; glyph: view.story.saved ? "bookmark-check" : "bookmark"; glyphSize: 15; glyphColor: view.story.saved ? c.accent : c.dim; tip: view.story.saved ? "Saved" : "Save"; keys: "s"; tipAlign: "right"; onClicked: view.app.toggleSaved(view.story) }
            AppIconButton { c: view.c; glyph: "external-link"; glyphSize: 15; tip: "Open in the browser"; keys: "o"; tipAlign: "right"; onClicked: view.app.openLink(view.story) }
        }
    }

    ListView {
        id: list
        y: view.toolbarH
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
        delegate: ArticlePage {
            width: list.width
            height: list.height
            view: list.parent           // this view (in here "view" would name the page's own property)
        }
        WheelHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            property real acc: 0
            onWheel: e => {
                if (cool.running) { cool.restart(); return }
                acc += Math.abs(e.angleDelta.x) > Math.abs(e.angleDelta.y) ? -e.angleDelta.x : -e.angleDelta.y
                if (Math.abs(acc) >= 120) { view.turn(acc > 0 ? 1 : -1); acc = 0; cool.restart() }
            }
        }
        Timer { id: cool; interval: 280 }
    }

    // The margins turn the page too: a click beside the text, with a chevron under the pointer
    Repeater {
        model: [-1, 1]
        delegate: Item {
            required property int modelData
            x: modelData < 0 ? 0 : view.spreadX + view.spreadW
            y: view.toolbarH
            width: view.spreadX; height: view.pageH
            visible: modelData < 0 ? view.page > 0 : view.page < view.pages.length - 1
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

    // Where we are: the page, and a line that fills as the article goes on
    Item {
        y: parent.height - view.footerH
        width: parent.width; height: view.footerH
        Rectangle {
            x: view.spreadX; y: 10; width: view.spreadW; height: 2; radius: 1; color: c.line
            Rectangle {
                width: parent.width * (view.pages.length > 1 ? (view.page + 1) / view.pages.length : 1)
                height: 2; radius: 1; color: c.primary
                Behavior on width { NumberAnimation { duration: 250 } }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 22
            text: view.pages.length ? (view.page + 1) + " / " + view.pages.length : ""
            font.family: c.font; font.pixelSize: 11; color: c.faint
        }
    }

    Keys.onPressed: e => {
        const k = e.key, shift = e.modifiers & Qt.ShiftModifier
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
        view.app.look.moved(e)
        if (k === Qt.Key_Right || k === Qt.Key_L || k === Qt.Key_PageDown || k === Qt.Key_Down || k === Qt.Key_J || (k === Qt.Key_Space && !shift)) turn(1)
        else if (k === Qt.Key_Left || k === Qt.Key_H || k === Qt.Key_PageUp || k === Qt.Key_Up || k === Qt.Key_K || (k === Qt.Key_Space && shift)) turn(-1)
        else if (k === Qt.Key_Home) list.currentIndex = 0
        else if (k === Qt.Key_End) list.currentIndex = pages.length - 1
        else if (k === Qt.Key_Escape || k === Qt.Key_Backspace) back()
        else if (k === Qt.Key_BracketRight) app.openNext(1)
        else if (k === Qt.Key_BracketLeft) app.openNext(-1)
        else if (k === Qt.Key_S) app.toggleSaved(story)
        else if (k === Qt.Key_O) app.openLink(story)
        else if (k === Qt.Key_Question) app.toggleSheet()
        else return
        e.accepted = true
    }
}
