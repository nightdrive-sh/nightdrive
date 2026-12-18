import QtQuick
import QtQuick.Window
import qs
import qs.kit

// A magazine (a PDF) as its own pages: a spread at a time, the cover alone on the right as in print, turned with ← → or
// a swipe. A narrow window shows one page. The pages are pictures lib/pdf.py renders at the height they are shown (the
// spread first, then the ones beside it); z or a double click shows the spread as wide as the window, to be scrolled.
FocusScope {
    id: view
    required property QtObject c
    required property QtObject t
    required property var app
    required property var library          // LibraryStore.qml
    signal back()

    property var book: ({})
    property bool zoomed: false
    readonly property int count: book.pages || 0
    readonly property real aspect: book.pw && book.ph ? book.pw / book.ph : 0.707

    function open(b) {
        book = b
        zoomed = false
        const p = (b.pos && b.pos.page) || 1
        Qt.callLater(() => { list.currentIndex = spreadOf(p); list.positionViewAtIndex(list.currentIndex, ListView.Beginning); want() })
    }
    function close() { keep(); library.flush(); back() }
    function turn(d) { list.currentIndex = Math.max(0, Math.min(spreads.length - 1, list.currentIndex + d)) }

    // The geometry: two pages side by side when both fit at a good size, else one
    readonly property int toolbarH: 58
    readonly property int footerH: 46
    readonly property real areaW: width - 64
    readonly property real areaH: height - toolbarH - footerH - 12
    readonly property bool twoUp: areaW >= 2 * areaH * aspect * 0.8
    readonly property real pageH: Math.floor(Math.min(areaH, areaW / ((twoUp ? 2 : 1) * aspect)))
    readonly property real zoomH: Math.floor(areaW / ((twoUp ? 2 : 1) * aspect))
    readonly property real shownH: zoomed ? zoomH : pageH
    readonly property int renderH: library.bucket(shownH * Screen.devicePixelRatio)

    // [[1], [2, 3], [4, 5] …]: the cover alone, as a magazine opens; one by one in a narrow window
    readonly property var spreads: {
        const out = []
        if (!count) return out
        out.push([1])
        for (let p = 2; p <= count; p += twoUp ? 2 : 1) out.push(twoUp && p + 1 <= count ? [p, p + 1] : [p])
        return out
    }
    function spreadOf(p) { return Math.max(0, spreads.findIndex(s => s.indexOf(p) >= 0)) }
    readonly property var shown: spreads[list.currentIndex] || []
    onTwoUpChanged: { const p = shown[0] || 1; Qt.callLater(() => { list.currentIndex = spreadOf(p); list.positionViewAtIndex(list.currentIndex, ListView.Beginning) }) }

    // The pages to render: these first, then the next spread and the one before
    function want() {
        if (!book.id) return
        const i = list.currentIndex
        const order = [].concat(spreads[i] || [], spreads[i + 1] || [], spreads[i - 1] || [], spreads[i + 2] || [])
        library.render(book.id, shownH * Screen.devicePixelRatio, order)
    }
    onRenderHChanged: want()
    function keep() {
        if (!book.id || !shown.length) return
        library.remember(book.id, { page: shown[0] }, shown[shown.length - 1] / Math.max(1, count))
    }
    Timer { id: keepTimer; interval: 600; onTriggered: view.keep() }

    Item {
        width: parent.width; height: view.toolbarH
        // Back as Tasks has it (TaskPageBar): a quiet pill, the chevron and where it goes back to (the source's name)
        AppButton {
            id: backButton
            x: 8; anchors.verticalCenter: parent.verticalCenter
            c: view.c; large: true; quiet: true
            glyph: "chevron-left"; glyphSize: 15
            label: view.app.sourceName
            maxWidth: 260
            tip: "Back to the shelf"; keys: "Esc  h"; tipAlign: "left"
            onClicked: view.close()
        }
        Text {
            anchors.left: backButton.right; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
            anchors.right: tools.left; anchors.rightMargin: 12
            textFormat: Text.PlainText; elide: Text.ElideRight
            text: (view.book.title || "") + (view.library.renderError ? "   ·   " + view.library.renderError : "")
            font.family: c.font; font.pixelSize: Theme.size.small; color: c.dim
        }
        Row {
            id: tools
            anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter
            AppIconButton { c: view.c; glyph: view.zoomed ? "zoom-out" : "zoom-in"; glyphSize: 15; tip: view.zoomed ? "The whole spread" : "Bigger"; keys: "z"; tipAlign: "right"; onClicked: view.zoomed = !view.zoomed }
        }
    }

    ListView {
        id: list
        y: view.toolbarH
        width: parent.width
        height: view.height - view.toolbarH - view.footerH
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        highlightMoveDuration: 300
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        interactive: !view.zoomed
        model: view.spreads.length
        cacheBuffer: Math.max(0, width)
        onCurrentIndexChanged: { view.want(); keepTimer.restart(); scroller.contentY = 0 }
        delegate: Flickable {
            id: spread
            required property int index
            readonly property var nums: view.spreads[index] || []
            width: list.width; height: list.height
            contentWidth: width
            contentHeight: Math.max(height, pagesRow.height + 12)
            interactive: view.zoomed
            boundsBehavior: Flickable.StopAtBounds
            Binding { target: spread; property: "contentY"; value: scroller.contentY; when: spread.index === list.currentIndex }
            Row {
                id: pagesRow
                spacing: 2                  // a hairline between the two pages, as the fold
                y: view.zoomed ? 6 : Math.round((spread.height - height) / 2)
                // The cover alone sits on the right, where it is in print
                x: Math.round((spread.width - width) / 2) + (view.twoUp && spread.nums.length === 1 && spread.nums[0] === 1 ? Math.round(width / 2) : 0)
                Repeater {
                    model: spread.nums
                    delegate: Rectangle {
                        id: page
                        required property int modelData
                        readonly property string file: view.library.rendered[view.library.key(view.book.id, view.renderH, modelData)] || ""
                        width: Math.round(view.shownH * view.aspect); height: Math.round(view.shownH)
                        color: c.raised
                        Text {
                            anchors.centerIn: parent
                            visible: pic.status !== Image.Ready
                            text: page.modelData
                            font.family: c.font; font.pixelSize: Theme.size.display; color: c.faint
                        }
                        Image {
                            id: pic
                            anchors.fill: parent
                            source: page.file ? "file://" + page.file : ""
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            smooth: true; mipmap: true
                            // The cache's cleanup took the file meanwhile: drawn again
                            onStatusChanged: if (status === Image.Error) view.library.lost(view.library.key(view.book.id, view.renderH, page.modelData))
                        }
                    }
                }
            }
            TapHandler { onDoubleTapped: view.zoomed = !view.zoomed }
        }
        WheelHandler {
            enabled: !view.zoomed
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
    // The zoomed spread's scroll, shared with its Flickable so the keys can scroll it too
    QtObject { id: scroller; property real contentY: 0 }
    function scroll(d) {
        const item = list.itemAtIndex(list.currentIndex)
        if (!item) return
        scroller.contentY = Math.max(0, Math.min(item.contentHeight - item.height, item.contentY + d))
    }

    // The margins turn the page too
    Repeater {
        model: [-1, 1]
        delegate: Item {
            required property int modelData
            x: modelData < 0 ? 0 : view.width - 64
            y: view.toolbarH
            width: 64; height: list.height
            visible: !view.zoomed && (modelData < 0 ? list.currentIndex > 0 : list.currentIndex < view.spreads.length - 1)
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

    Item {
        y: parent.height - view.footerH
        width: parent.width; height: view.footerH
        AppProgress {
            x: 32; y: 10; width: parent.width - 64
            c: view.c
            value: view.shown.length ? view.shown[view.shown.length - 1] / Math.max(1, view.count) : 0
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 22
            text: view.shown.length ? view.shown.join("–") + " / " + view.count : ""
            font.family: c.font; font.pixelSize: Theme.size.caption; color: c.faint
        }
    }

    Keys.onPressed: e => {
        const k = e.key, shift = e.modifiers & Qt.ShiftModifier
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return
        view.app.look.moved(e)
        if (k === Qt.Key_Right || k === Qt.Key_PageDown || (k === Qt.Key_Space && !shift && !zoomed)) turn(1)
        // ← on the first spread goes back to the shelf, as h and Esc do; a held one stops there
        else if (k === Qt.Key_Left && list.currentIndex === 0 && !zoomed) { if (!e.isAutoRepeat) close() }
        else if (k === Qt.Key_Left || k === Qt.Key_PageUp || (k === Qt.Key_Space && shift && !zoomed)) turn(-1)
        else if (zoomed && (k === Qt.Key_Down || k === Qt.Key_J || k === Qt.Key_Space)) scroll(shift ? -list.height * 0.8 : k === Qt.Key_Space ? list.height * 0.8 : 80)
        else if (zoomed && (k === Qt.Key_Up || k === Qt.Key_K)) scroll(-80)
        else if (!zoomed && (k === Qt.Key_Down || k === Qt.Key_J)) turn(1)
        else if (!zoomed && (k === Qt.Key_Up || k === Qt.Key_K)) turn(-1)
        else if (k === Qt.Key_Home) list.currentIndex = 0
        else if (k === Qt.Key_End) list.currentIndex = spreads.length - 1
        else if (k === Qt.Key_Z) zoomed = !zoomed
        else if (k === Qt.Key_Escape && zoomed) zoomed = false
        else if (k === Qt.Key_Escape || k === Qt.Key_Backspace || k === Qt.Key_H) close()
        else { app.windowKey(e); return }
        e.accepted = true
    }
}
