import QtQuick
import QtQuick.Layouts
import QtQuick.Pdf
import QtQuick.Window
import qs
import qs.kit

// The sidebar, at the window's right (⌘B ⇧F or the button at the top right hide it, #5458): the pages small, one under
// another, the one in sight framed; a click goes to it. A document with contents (its outline) has them as well, a
// switch over the list choosing which shows: the chapters indented by level, each with its page, the one the view is
// in lit.
AppSidebar {
    id: root
    required property PdfDocument doc
    property int page: 0
    property real pageY: 0                           // how far down the page the view is, in points
    property string tab: "pages"                    // "pages" or "contents", kept over a reload
    readonly property bool hasOutline: doc.outline.length > 0
    readonly property string shown: hasOutline ? tab : "pages"
    signal goTo(int page, real y)                    // y: points down the page, 0 its top

    readonly property int thumbW: 116                // the widest page's thumbnail
    readonly property real k: doc.maxW > 0 ? thumbW / doc.maxW : 0.2

    // The contents' row the view is in: the last that starts before the place in sight (a third down the view)
    readonly property int outlineAt: {
        let at = -1
        for (let i = 0; i < doc.outline.length; i++) {
            const o = doc.outline[i]
            if (o.page < page || o.page === page && o.y <= pageY + 1) at = i
        }
        return at
    }
    onPageChanged: follow()
    onShownChanged: Qt.callLater(follow)
    function follow() {
        if (shown === "pages" && thumbs.count > page) thumbs.positionViewAtIndex(page, ListView.Contain)
        else if (shown === "contents" && outlineAt >= 0) contents.positionViewAtIndex(outlineAt, ListView.Contain)
    }

    // No app name: the file's name at the bar's left says what this is; the header's line holds only the button that
    // hides the sidebar (shell.qml), on the raised ground a titled sidebar has
    raised: true
    headerHeight: 64
    ownList: true
    spacing: 10

    AppSegments {
        Layout.alignment: Qt.AlignHCenter
        visible: root.hasOutline
        c: root.c
        current: root.shown === "contents" ? 1 : 0
        options: [{ label: "Pages", glyph: "layout-grid", tip: "The pages, small" },
                  { label: "Contents", glyph: "list-tree", tip: "The document's contents" }]
        onPicked: i => root.tab = i === 1 ? "contents" : "pages"
    }

    ListView {
        id: thumbs
        visible: root.shown === "pages"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 12
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: Math.max(0, Math.round(height))
        model: root.doc.ready && root.doc.sizes.length === root.doc.pageCount ? root.doc.pageCount : 0
        TouchScroll { view: thumbs }
        delegate: Item {
            id: thumb
            required property int index
            readonly property var size: root.doc.sizes[index] || { w: 595, h: 842 }
            readonly property bool current: index === root.page
            width: thumbs.width
            height: frame.height + number.height + 4
            Rectangle {
                id: frame
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.round(thumb.size.w * root.k) + 8
                height: Math.round(thumb.size.h * root.k) + 8
                radius: 5
                color: thumb.current ? root.c.primary : hover.hovered ? root.c.hover : "transparent"
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width - 8; height: parent.height - 8
                    color: "white"
                    PdfPageImage {
                        anchors.fill: parent
                        document: root.doc
                        currentFrame: thumb.index
                        sourceSize.width: Math.round(width * Screen.devicePixelRatio)
                        asynchronous: true
                        smooth: true
                        fillMode: Image.Stretch
                    }
                }
            }
            Text {
                id: number
                anchors.top: frame.bottom; anchors.topMargin: 3
                anchors.horizontalCenter: parent.horizontalCenter
                text: String(thumb.index + 1)
                font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
                font.weight: thumb.current ? Theme.weight.demibold : Font.Normal
                color: thumb.current ? root.c.title : root.c.faint
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: root.goTo(thumb.index, 0) }
        }
    }

    ListView {
        id: contents
        visible: root.shown === "contents"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 2
        boundsBehavior: Flickable.StopAtBounds
        model: root.doc.outline
        readonly property int step: 14              // a level's indent
        TouchScroll { view: contents }
        delegate: Item {
            id: entry
            required property var modelData
            required property int index
            width: contents.width
            height: row.height
            AppNavRow {
                id: row
                x: inset + Math.min(4, entry.modelData.level) * contents.step
                width: entry.width - x - inset
                c: root.c
                glyph: entry.modelData.level === 0 ? "bookmark" : "dot"
                label: entry.modelData.title || "Page " + (entry.modelData.page + 1)
                count: String(entry.modelData.page + 1)
                selected: entry.index === root.outlineAt
                onClicked: root.goTo(entry.modelData.page, entry.modelData.y)
            }
        }
    }
}
