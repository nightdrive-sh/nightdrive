import QtQuick
import QtQuick.Pdf
import QtQuick.Shapes
import QtQuick.Window
import "Zoom.js" as Z

// One page in the list (Pages.qml's delegate): the paper, its picture rendered at the pixels it is drawn at, the
// search's matches over it, the selected text, and the mouse on it. A drag selects the text (one page's at a time, as
// PDFium selects), a click on a link follows it, a click elsewhere lets the selection go, a right click opens the menu
// (Copy, and Copy Link on a link). A finger's touch goes on to the list, which scrolls.
Item {
    id: slot
    required property int index
    required property Item pages            // Pages.qml: the zoom, the search, the selection
    readonly property PdfDocument doc: pages.doc
    readonly property var size: doc.sizes[index] || { w: 595, h: 842 }
    readonly property var drawn: Z.pageSize(size.w, size.h, pages.zoom)
    readonly property real ppt: drawn.w / size.w           // pixels per point at this zoom
    readonly property real paperX: paper.x
    readonly property bool mine: pages.selPage === index   // the selection is on this page
    width: pages.contentWidth
    height: drawn.h

    // The selection is kept in points by Pages, so it holds over a zoom and over this page being made again
    function applySelection() {
        if (!mine) { if (sel.text) sel.clear(); return }
        if (pages.selAll) { sel.selectAll(); return }
        const a = Qt.point(pages.selFrom.x * ppt, pages.selFrom.y * ppt)
        const b = Qt.point(pages.selTo.x * ppt, pages.selTo.y * ppt)
        if (span(a, b) || Math.hypot(b.x - a.x, b.y - a.y) < 2) return
        // PDFium selects only from a character to a character: an end in the margin or between the lines moves along
        // the drag to the nearest text, so a drag from beside a paragraph still takes its lines. The start's is the
        // same all through a drag: looked for once, and again only once the pointer has gone a little further (each
        // look asks PDFium up to ~80 times: over a blank part of the page on every move it lagged)
        const from = a.x + "," + a.y
        if (startFor !== from || !startAt && Math.hypot(b.x - triedAt.x, b.y - triedAt.y) > 24 * ppt) {
            startFor = from
            triedAt = b
            startAt = onText(a, b)
        }
        if (startAt) span(startAt, onText(b, startAt) || b)
    }
    property string startFor: ""
    property var startAt: null
    property point triedAt
    function span(a, b) {
        sel.from = a
        sel.to = b
        return sel.text !== ""
    }
    // Whether a character is at p: PDFium gives text only between two characters, so to one further along the line,
    // either way (a short span misses: it may end on the same character)
    function hit(p) { return span(p, Qt.point(p.x + 30 * ppt, p.y)) || span(Qt.point(p.x - 30 * ppt, p.y), p) }
    // p, if a character is there, else the first point with one on the way: along p's line into the page first (a drag
    // from the margin beside a line starts at its first word, one past its end stops at its last), then straight
    // towards q (from between two paragraphs). null when none is.
    function onText(p, q) {
        return walk(p, Qt.point(p.x < paper.width / 2 ? paper.width : 0, p.y)) || walk(p, q)
    }
    function walk(p, q) {
        const n = Math.min(20, Math.ceil(Math.hypot(q.x - p.x, q.y - p.y) / (6 * ppt)))
        for (let i = 0; i <= n; i++) {
            const t = n ? Qt.point(p.x + (q.x - p.x) * i / n, p.y + (q.y - p.y) * i / n) : p
            if (hit(t)) return t
        }
        return null
    }
    onPptChanged: if (mine) Qt.callLater(applySelection)
    Connections { target: slot.pages; function onSelectionMoved() { slot.applySelection() } }
    Component.onCompleted: if (mine) applySelection()

    // The page's links, in points: { url, page, location } (page -1 for a web link)
    PdfLinkModel { id: links; document: slot.doc; page: slot.index }
    function linkAt(x, y) {
        const xp = x / ppt, yp = y / ppt
        for (let r = 0; r < links.rowCount(); r++) {
            const i = links.index(r, 0)
            const b = links.data(i, 257)                      // QPdfLinkModel::Role::Rectangle
            if (xp < b.x || xp > b.x + b.width || yp < b.y || yp > b.y + b.height) continue
            return { url: String(links.data(i, 258) || ""), page: links.data(i, 259), location: links.data(i, 260) }
        }
        return null
    }

    // The paper, white as printed whatever the theme: a PDF's own colours are drawn on it
    Rectangle {
        id: paper
        x: Math.round((slot.width - slot.drawn.w) / 2)
        width: slot.drawn.w; height: slot.drawn.h
        color: "white"
        PdfPageImage {
            anchors.fill: parent
            document: slot.doc
            currentFrame: slot.index
            // The page's pixels at the zoom it is rendered at; the picture before stays until the new one is ready, so a
            // zoom never blanks a page
            readonly property var px: Z.renderSize(slot.size.w * Z.PX_PER_PT * slot.pages.renderZoom,
                                                   slot.size.h * Z.PX_PER_PT * slot.pages.renderZoom, Screen.devicePixelRatio)
            sourceSize.width: px.w
            asynchronous: true
            retainWhileLoading: true
            smooth: true
            fillMode: Image.Stretch
        }

        // The search's matches on the page, and the current one stronger, in points scaled to the page
        Shape {
            anchors.fill: parent
            visible: slot.pages.search.query !== ""
            ShapePath {
                strokeWidth: -1
                fillColor: slot.pages.hitColor
                scale: Qt.size(slot.ppt, slot.ppt)
                PathMultiline { id: hits }
            }
        }
        // The selected text
        Shape {
            anchors.fill: parent
            visible: slot.mine
            ShapePath {
                strokeWidth: -1
                fillColor: slot.pages.selColor
                scale: Qt.size(slot.ppt, slot.ppt)
                PathMultiline { paths: sel.geometry }
            }
        }
        Shape {
            anchors.fill: parent
            visible: slot.pages.search.shown > 0 && slot.pages.search.currentPage === slot.index
            ShapePath {
                strokeWidth: 2 / slot.ppt
                strokeColor: slot.pages.currentColor
                fillColor: slot.pages.currentFill
                scale: Qt.size(slot.ppt, slot.ppt)
                PathMultiline { paths: slot.pages.search.currentResultBoundingPolygons }
            }
        }
        // Again as the search finds more: only when this page's changed, as each sets the shape's paths anew
        function showHits(fresh) {
            const now = slot.pages.search.query ? slot.pages.search.boundingPolygonsOnPage(slot.index) : []
            if (fresh || now.length !== hits.paths.length) hits.paths = now
        }
        Connections {
            target: slot.pages.search
            function onFoundChanged() { paper.showHits(false) }
            function onQueryChanged() { paper.showHits(true) }
        }
        Component.onCompleted: showHits(true)

        PdfSelection {
            id: sel
            anchors.fill: parent
            document: slot.doc
            page: slot.index
            renderScale: slot.ppt
            onTextChanged: if (slot.mine) slot.pages.selText = text
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            hoverEnabled: true
            preventStealing: true             // a drag with the mouse selects; the list doesn't take it to scroll
            property bool overLink: false
            property bool dragged: false
            property point from
            cursorShape: overLink ? Qt.PointingHandCursor : Qt.IBeamCursor
            onPressed: m => {
                if (m.source !== Qt.MouseEventNotSynthesized) { m.accepted = false; return }
                dragged = false
                from = Qt.point(m.x, m.y)
                slot.pages.pressed()
            }
            onPositionChanged: m => {
                if (pressed && (m.buttons & Qt.LeftButton)) {
                    if (!dragged && Math.hypot(m.x - from.x, m.y - from.y) < 4) return
                    if (!dragged) { dragged = true; slot.pages.selectFrom(slot.index, from.x / slot.ppt, from.y / slot.ppt) }
                    slot.pages.selectTo(slot, m.x, m.y)
                    return
                }
                overLink = !!slot.linkAt(m.x, m.y)
            }
            onExited: overLink = false
            onReleased: slot.pages.dragging = null
            onClicked: m => {
                if (m.button === Qt.RightButton) { slot.pages.menuAt(slot, m.x, m.y); return }
                if (dragged) return
                const l = slot.linkAt(m.x, m.y)
                if (l) slot.pages.follow(l)
                else slot.pages.clearSelection()
            }
        }
    }
    // Where the pointer is in the page, for a drag the list scrolls on under (Pages' edge timer)
    function dragTo(x, y) { pages.selectTo(slot, x - paper.x, y) }
}
