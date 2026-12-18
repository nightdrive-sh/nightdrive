import QtQuick
import QtQuick.Pdf
import QtQuick.Window
import qs
import "Zoom.js" as Z

// The document's pages one under another, scrolled down as a web page is. A page is made only as it comes near the
// view (a ListView's delegates: those in sight and a screen's worth either way), and its picture is rendered then, in
// PDFium's thread, at the pixels it is drawn at: sharp at any zoom, and a 400-page PDF opens as fast as a short one.
// The zoom follows the window (fit the width, the default, or the whole page) until ⌘+ ⌘−, Ctrl+wheel or a pinch set
// one of its own; the rules are Zoom.js's. A zoom keeps the point under the pointer (or the view's middle) where it is.
ListView {
    id: list
    required property QtObject c
    required property PdfDocument doc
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
    function settle() {
        const i = pageAt(contentY + height / 3)
        if (i >= 0) page = i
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

    delegate: Item {
        id: slot
        required property int index
        readonly property var size: list.doc.sizes[index] || { w: 595, h: 842 }
        readonly property var drawn: Z.pageSize(size.w, size.h, list.zoom)
        width: list.contentWidth
        height: drawn.h

        // The paper, white as printed whatever the theme: a PDF's own colours are drawn on it
        Rectangle {
            x: Math.round((slot.width - slot.drawn.w) / 2)
            width: slot.drawn.w; height: slot.drawn.h
            color: "white"
            PdfPageImage {
                anchors.fill: parent
                document: list.doc
                currentFrame: slot.index
                // The page's pixels at the zoom it is rendered at; the picture before stays until the new one is
                // ready, so a zoom never blanks a page
                readonly property var px: Z.renderSize(slot.size.w * Z.PX_PER_PT * list.renderZoom,
                                                       slot.size.h * Z.PX_PER_PT * list.renderZoom, Screen.devicePixelRatio)
                sourceSize.width: px.w
                asynchronous: true
                retainWhileLoading: true
                smooth: true
                fillMode: Image.Stretch
            }
        }
    }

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
