import QtQuick
import QtQuick.Pdf
import qs
import "Zoom.js" as Z

// The document's pages one under another, scrolled down as a web page is. A page is made only as it comes near the
// view (a ListView's delegates: those in sight and a screen's worth either way), and its picture is rendered then, in
// PDFium's thread, at the pixels it is drawn at: sharp at any zoom, and a 400-page PDF opens as fast as a short one.
// The zoom follows the window (fit the width, the default, or the whole page) until ⌘+ ⌘−, Ctrl+wheel or a pinch set
// one of its own; the rules are Zoom.js's. A zoom keeps the point under the pointer (or the view's middle) where it is.
// Each page is a PageSlot (its matches, its selected text, its links); the selection and the search's place are kept
// here, so they hold while pages are made and let go as the view moves.
ListView {
    id: list
    required property QtObject c
    required property PdfDocument doc
    required property PdfSearchModel search        // Search.qml
    property string fit: "width"                   // "width" or "page": what the zoom follows while it has none of its own
    property real own: 0                           // a zoom set by hand; 0 while it fits
    readonly property real fitZoom: fit === "page" ? Z.fitPage(width, height, doc.maxW, doc.maxH) : Z.fitWidth(width, doc.maxW)
    readonly property real zoom: own > 0 ? own : fitZoom
    // The zoom pages are rendered at: held while fingers pinch, so a pinch scales the pictures there are and each page
    // is rendered again once, at the end, not on every frame of it
    property bool pinching: false
    property real heldZoom: 1
    readonly property real renderZoom: pinching || wheeling.running ? heldZoom : zoom
    // Ctrl and the wheel hold it the same way, until the wheel has rested a moment
    Timer { id: wheeling; interval: 250 }
    property int page: 0                           // the page at the view's top third, from 0
    readonly property real minY: originY - topMargin
    readonly property real maxY: Math.max(minY, originY + contentHeight + bottomMargin - height)

    // The colours over the paper, white whatever the theme: the search's matches, the current one, the selection
    readonly property color hitColor: Qt.rgba(1, 0.78, 0.1, 0.38)
    readonly property color currentFill: Qt.rgba(1, 0.55, 0, 0.45)
    readonly property color currentColor: Qt.rgba(0.85, 0.35, 0, 0.9)
    readonly property color selColor: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.32)

    // The selection: on one page (PDFium's), from and to in that page's points, or all its text (⌘A)
    property int selPage: -1
    property point selFrom
    property point selTo
    property bool selAll: false
    property string selText: ""
    signal selectionMoved()
    // A link clicked (follow), a right click on a page (its slot, x, y in the paper): the window's to do
    signal linkClicked(var link)
    signal menuAsked(Item slot, real x, real y)
    signal pressed()                               // the mouse on a page: the keys come back to the pages
    function follow(l) { linkClicked(l) }
    function menuAt(s, x, y) { menuAsked(s, x, y) }

    function selectFrom(i, x, y) {
        selText = ""
        selAll = false
        selPage = i
        selFrom = Qt.point(x, y)
        selTo = selFrom
        selectionMoved()
    }
    // A drag on: x, y in the slot's paper; the list scrolls on while it is held near the top or the bottom
    property Item dragging: null
    property point dragAt
    function selectTo(s, x, y) {
        if (s.index !== selPage) return
        dragging = s
        dragAt = mapFromItem(s, x + s.paperX, y)
        selTo = Qt.point(x / s.ppt, y / s.ppt)
        selectionMoved()
    }
    function selectPage(i) {
        if (i < 0 || i >= count) return
        selText = ""
        selPage = i
        selAll = true
        selectionMoved()
    }
    function clearSelection() {
        if (selPage < 0) return
        selPage = -1; selAll = false; selText = ""
        selectionMoved()
    }
    Timer {
        interval: 16; repeat: true
        running: list.dragging !== null
        onTriggered: {
            const y = list.dragAt.y, edge = 36
            const dy = y < edge ? -(edge - y) / 2 : y > list.height - edge ? (y - list.height + edge) / 2 : 0
            if (!dy) return
            const to = list.clampY(list.contentY + Math.min(40, Math.max(-40, dy)))
            if (to === list.contentY) return
            list.contentY = to
            const s = list.dragging
            if (s) { const p = list.mapToItem(s, list.dragAt.x, list.dragAt.y); s.dragTo(p.x, p.y) }
        }
    }

    model: doc.ready && doc.sizes.length === doc.pageCount ? doc.pageCount : 0
    clip: true
    spacing: Z.GAP
    topMargin: Z.GAP
    bottomMargin: Z.GAP
    // Wider than the view once a page is: then it scrolls sideways too
    contentWidth: Math.max(width, Math.round(doc.maxW * Z.PX_PER_PT * zoom) + 2 * Z.MARGIN)
    flickableDirection: Flickable.AutoFlickIfNeeded
    boundsBehavior: Flickable.StopAtBounds
    cacheBuffer: Math.max(0, Math.round(height))
    keyNavigationEnabled: false                    // the window's keys scroll it (shell.qml)

    onContentYChanged: settle()
    onModelChanged: Qt.callLater(settle)
    property real pageY: 0                         // how far down that page the view's top third is, in points
    function settle() {
        const i = pageAt(contentY + height / 3)
        if (i >= 0) page = i
        const it = itemAtIndex(page)
        pageY = it ? Math.max(0, (contentY + height / 3 - it.y) / it.ppt) : 0
    }
    // The page at content height y; between two (the gap), the one above
    function pageAt(y) {
        const x = contentWidth / 2
        let i = indexAt(x, y)
        if (i < 0) i = indexAt(x, y - Z.GAP)
        return i
    }

    function clampY(y) { return Math.max(minY, Math.min(maxY, y)) }

    // A page's top, a gap under the view's top edge (the last pages as far as the end lets them go)
    function goTo(i) {
        if (count < 1) return
        i = Math.max(0, Math.min(count - 1, i))
        glide.stop()
        positionViewAtIndex(i, ListView.Beginning)
        const it = itemAtIndex(i)
        if (it) contentY = clampY(Math.min(contentY, it.y - Z.GAP))
        page = i
    }
    // Space and ⇧Space: the next page's top, or back to this one's (Zoom.pageStep)
    function stepPage(d) {
        const at = Math.max(0, pageAt(contentY + Z.GAP + 1))
        const it = itemAtIndex(at)
        goTo(Z.pageStep(at, it ? contentY + Z.GAP - it.y : 0, d, count))
    }
    // j k and the arrows: a short glide, which a held key's repeats carry on from where the last was going
    function scrollBy(dy) {
        const from = glide.running ? glide.to : contentY
        glide.stop()
        glide.from = contentY
        glide.to = clampY(from + dy)
        glide.start()
    }
    NumberAnimation { id: glide; target: list; property: "contentY"; duration: 140; easing.type: Easing.OutCubic }

    // Zooms with the point at (ax, ay) in the view kept in its place: change() sets the zoom or the fit
    function keeping(change, ax, ay) {
        if (count < 1) { change(); return }
        glide.stop()
        const i = Math.max(0, pageAt(contentY + ay))
        const it = itemAtIndex(i)
        const frac = it && it.height > 0 ? (contentY + ay - it.y) / it.height : 0
        const oldW = contentWidth
        change()
        forceLayout()
        positionViewAtIndex(i, ListView.Beginning)
        const now = itemAtIndex(i)
        if (now) contentY = clampY(Z.keepY(frac, now.y, now.height, ay))
        contentX = Z.keepX(contentX, oldW, contentWidth, ax, width)
        settle()
    }
    function zoomTo(z, ax, ay) {
        z = Z.clamp(z)
        if (Math.abs(z - zoom) < 0.0005) return
        keeping(() => { own = z }, ax === undefined ? width / 2 : ax, ay === undefined ? height / 2 : ay)
    }
    function zoomIn() { zoomTo(Z.stepIn(zoom)) }
    function zoomOut() { zoomTo(Z.stepOut(zoom)) }
    // A link's or the contents' place: page i, y points down it (or its top, for none)
    function goToPoint(i, y) {
        goTo(i)
        const it = itemAtIndex(page)
        if (it && y > 0) { contentY = clampY(it.y + y * it.ppt - Z.GAP); settle() }
    }
    // A place kept (Places.qml): page i with y points of it at the view's top third, where pageY measures it
    function restore(i, y) {
        goTo(i)
        const it = itemAtIndex(page)
        if (it && y > 0) { contentY = clampY(it.y + y * it.ppt - height / 3); settle() }
    }
    // The search's current match into sight, a third down the view, where it isn't in sight already (r in points)
    function reveal(i, r) {
        if (count < 1 || i < 0) return
        glide.stop()
        let it = itemAtIndex(i)
        if (!it) { positionViewAtIndex(i, ListView.Beginning); it = itemAtIndex(i) }
        if (!it) return
        const top = it.y + r.y * it.ppt, bottom = top + r.height * it.ppt
        if (top < contentY + 8 || bottom > contentY + height - 8) contentY = clampY(top - height / 3)
        const left = it.paperX + r.x * it.ppt, right = left + r.width * it.ppt
        if (left < contentX || right > contentX + width)
            contentX = Math.max(0, Math.min(contentWidth - width, left - width / 3))
        settle()
    }

    // ⌘0, and the bar's Width and Page: the zoom follows the window again
    function fitTo(f) { keeping(() => { fit = f; own = 0 }, width / 2, height / 3) }   // the page the bar names stays

    // A pinch on the touchpad (or a touch screen): the zoom follows the fingers, kept under them
    PinchHandler {
        target: null
        property real from: 1
        onActiveChanged: {
            if (active) { from = list.zoom; list.heldZoom = list.zoom; list.pinching = true }
            else list.pinching = false
        }
        onActiveScaleChanged: if (active) list.zoomTo(from * activeScale, centroid.position.x, centroid.position.y)
    }
    // Ctrl and the wheel (or two fingers), as in a browser
    WheelHandler {
        target: null
        acceptedModifiers: Qt.ControlModifier
        onWheel: e => {
            if (!list.pinching && !wheeling.running) list.heldZoom = list.zoom
            wheeling.restart()
            list.zoomTo(list.zoom * Math.pow(1.0015, e.angleDelta.y), point.position.x, point.position.y)
        }
    }
    // Not with Ctrl, which zooms (above): the view would scroll under the pointer as well
    TouchScroll { view: list; sideways: true; acceptedModifiers: Qt.NoModifier }

    delegate: PageSlot { pages: list }

    // Where the view is in a long document: a thin bar at the right edge while it moves
    Rectangle {
        parent: list
        visible: list.visibleArea.heightRatio < 1
        opacity: list.moving || glide.running || hide.running ? 0.55 : 0
        Behavior on opacity { NumberAnimation { duration: 250 } }
        x: list.width - 6; width: 3; radius: 1.5
        y: Math.max(0, list.visibleArea.yPosition) * list.height
        height: Math.max(24, list.visibleArea.heightRatio * list.height)
        color: list.c.dim
        Timer { id: hide; interval: 700; running: false }
        Connections { target: list; function onContentYChanged() { hide.restart() } }
    }
}
