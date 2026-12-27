import QtQuick
import QtQuick.Effects
import qs
import qs.kit

// The stories as a list, as Inbox's messages (its MessageList): a row each, its picture small at the left, the headline,
// and under it in grey the feed and how long ago (#5401; the summary's start went, #5408: it seldom fit). No dot marks an unread one: its
// headline is bold and bright and its feed in the theme's colour, as on the front page; a read one's headline is plain
// grey and its picture dimmer (#5406). The front page's other face (Front.qml's list): the same stories, the same keys. Beside the
// story being read (split, Front's pane at the right) a click picks a story and a double click opens it in the whole
// window, as in Inbox; alone a click opens it, as the cards do.
ListView {
    id: list
    required property QtObject c
    required property var app               // the window: feedName(), ago()
    property var stories: []
    property int current: 0                 // the keyboard's story, an index into stories (Front's, which moves it)
    property string currentId: ""           // its id: stories may already be others
    property bool active: false             // the keys are here: the current row has the kit's frame
    property bool split: false              // the story shows beside the list: a click picks, a double click opens
    signal open(int index)
    signal pick(int index)
    signal menu(int index, Item item, point pos)    // a right click on a row

    TouchScroll { view: list; onWheel: list.scrolled() }
    clip: true
    spacing: 2
    boundsBehavior: Flickable.StopAtBounds
    currentIndex: current
    highlightFollowsCurrentItem: false
    // The keys' story comes in sight as they move it. Not when only its number changed, as a fetch put stories above it
    // (Front.relayout): a list scrolled away from it stays where it was
    property bool still: false
    onCurrentIndexChanged: if (!still && !held) positionViewAtIndex(currentIndex, ListView.Contain)

    // New stories, or one read, start a ListView over from its top: the row at the top goes back there, by its story and
    // how far it was scrolled past, as the rows aren't all as high. Also how the place is kept (ReaderPlace.qml, #5904)
    onStoriesChanged: {
        const at = place(), was = model || []
        saw = sees(was.findIndex(s => s.id === currentId))
        model = stories
        if (at) toPlace(at, was)
    }
    Component.onCompleted: if (!model) model = stories
    property bool saw: false                // the keys' story was in sight before the last new stories
    // A place put back holds while the window gets its size, as its rows' heights come from the width, until the user
    // scrolls, moves the pick or picks another source (Front.first)
    property var held: null
    function resume(at) { held = at; saw = false; toPlace(at, null) }
    function again() { if (held) toPlace(held, null) }
    // Scrolled by the user: also between new stories and Front's relayout of them, which would go back to the pick (#6167)
    function scrolled() { held = null; saw = false }
    // A list not in sight yet (an article came back over it) has no rows to scroll: it goes there once it shows
    onVisibleChanged: if (visible && held) Qt.callLater(again)
    Timer { interval: 1500; running: !!list.held && list.visible; onTriggered: list.held = null }
    function place() {
        if (held) return held
        const i = count ? indexAt(width / 2, contentY) : -1
        // Between two rows: the one after the gap
        const n = i >= 0 ? i : count ? indexAt(width / 2, contentY + spacing) : -1
        const row = n >= 0 ? itemAtIndex(n) : null
        return row && model[n] ? { id: model[n].id, dy: Math.round(contentY - row.y), row: n } : null
    }
    // at: from place(); was: the stories then, when known. One that is gone gives its place to the next that isn't
    function toPlace(at, was) {
        let i = stories.findIndex(s => s.id === at.id), dy = at.dy
        for (let n = at.row + 1; i < 0 && was && n < was.length; n++) { i = stories.findIndex(s => s.id === was[n].id); dy = 0 }
        if (i < 0) { i = Math.min(at.row, stories.length - 1); dy = 0 }
        if (i < 0) return
        forceLayout()
        positionViewAtIndex(i, ListView.Beginning)
        // The end of the list holds the row lower than it was
        contentY = Math.max(originY, Math.min(contentY + dy, originY + Math.max(0, contentHeight - height)))
    }
    function sees(i) {
        const row = itemAtIndex(i)
        return !!row && row.y + row.height > contentY && row.y < contentY + height
    }
    // A page of rows for PgUp PgDn and ← →: as many as show
    readonly property int perPage: Math.max(1, Math.floor(height / 80))

    delegate: AppRow {
        id: row
        required property var modelData
        required property int index
        readonly property bool unread: !modelData.read
        readonly property var image: modelData.image || null
        width: ListView.view.width
        implicitHeight: Math.max(rowCol.implicitHeight, thumb.height) + 28
        c: list.c
        selected: index === list.current
        active: list.active
        TapHandler {
            onTapped: list.split ? list.pick(row.index) : list.open(row.index)
            onDoubleTapped: if (list.split) list.open(row.index)
        }
        AppRightTap { onTapped: p => list.menu(row.index, row, p.position) }

        // The picture, small and with the kit's corners; a story without one keeps its place, so the headlines line up
        Rectangle {
            id: thumb
            x: list.c.rowPad
            anchors.verticalCenter: parent.verticalCenter
            width: 52; height: 52; radius: list.c.radius
            color: list.c.hover
            Text {
                visible: !row.image
                anchors.centerIn: parent
                text: Icons.g("newspaper")
                font.family: Icons.familyLight; font.pixelSize: 18
                color: list.c.faint
            }
            Image {
                anchors.fill: parent
                visible: !!row.image
                source: row.image ? "file://" + row.image.path : ""
                sourceSize.width: 104; sourceSize.height: 104
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                opacity: row.modelData.read ? 0.6 : 1
                // clip doesn't round a child's corners: the picture is cut to a rounded box of its own size
                layer.enabled: true
                layer.effect: MultiEffect { maskEnabled: true; maskSource: thumbMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
            }
            Rectangle {
                id: thumbMask
                width: thumb.width; height: thumb.height; radius: thumb.radius
                visible: false
                layer.enabled: true
            }
        }
        Column {
            id: rowCol
            anchors.left: thumb.right; anchors.leftMargin: 14
            anchors.right: parent.right; anchors.rightMargin: list.c.rowPad
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            // Plain text: a headline is the feed's, which Qt would read as HTML if it held a tag
            Text {
                id: titleText
                width: parent.width
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
                lineHeight: 1.1         // a two-line headline breathes a little; the line under it comes closer instead
                text: row.modelData.title || ""
                font.family: list.c.font; font.pixelSize: Theme.size.text
                font.weight: row.unread ? Theme.weight.demibold : Theme.weight.normal
                color: row.selected || row.unread ? list.c.title : list.c.dim
            }
            // The feed and how long ago: one grey line. Saved and Read later before it, as the cards show them
            Row {
                width: parent.width
                spacing: 6
                Text {
                    id: marks
                    visible: text !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    text: [row.modelData.later ? Icons.g("clock") : "", row.modelData.saved ? Icons.g("bookmark") : ""].filter(x => x).join(" ")
                    font.family: Icons.family; font.pixelSize: 12
                    color: list.c.accent
                }
                // The feed apart, in the theme's colour while unread; what the time leaves it
                Text {
                    id: feedText
                    readonly property real room: parent.width - (marks.visible ? marks.width + parent.spacing : 0)
                    width: Math.max(0, Math.min(implicitWidth, room - ago.implicitWidth - parent.spacing))
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    text: list.app.feedName(row.modelData.feed)
                    font.family: list.c.font; font.pixelSize: Theme.size.small
                    color: row.unread ? list.c.primary : list.c.faint
                }
                Text {
                    id: ago
                    textFormat: Text.PlainText
                    // The row's spacing stands for the two spaces before the dot
                    text: "·  " + list.app.ago(row.modelData.published)
                    font.family: list.c.font; font.pixelSize: Theme.size.small; color: list.c.faint
                }
            }
        }
    }
}
