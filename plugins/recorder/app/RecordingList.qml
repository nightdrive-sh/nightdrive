import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The recordings in the folder, newest first (Store.recordings): ↑ ↓ move, ⏎ opens one (in a narrow window, its own
// page), the marked ones (RecordingMarks) have the kit's checked bar and the header counts them. Empty, a line on how to
// make the first; a folder that can't be read, what went wrong.
Item {
    id: list
    required property QtObject c
    required property var app
    required property var store
    required property var marks
    readonly property alias view: view

    // The header: "Recordings" and how many, level with the view's
    Text {
        id: head
        anchors.left: parent.left; anchors.leftMargin: list.c.pad + 16      // Tasks' indent, over the rows' words (#3977)
        anchors.top: parent.top; anchors.topMargin: 16
        text: "Recordings"
        font.family: list.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: list.c.dim
    }
    Text {
        anchors.right: parent.right; anchors.rightMargin: list.c.pad + 16
        anchors.verticalCenter: head.verticalCenter
        visible: list.store.recordings.length > 0
        text: list.marks.count ? list.marks.count + " of " + list.store.recordings.length + " marked" : list.store.recordings.length
        font.family: list.c.font; font.pixelSize: Theme.size.caption
        color: list.c.faint
    }

    ListView {
        id: view
        TouchScroll { view: view }
        // A plain click on the free space lets go of the marks (#4949)
        AppBlankTap { view: view; onBlank: list.marks.clear() }
        anchors.fill: parent
        anchors.topMargin: 40
        anchors.leftMargin: list.c.pad; anchors.rightMargin: list.c.pad
        clip: true
        spacing: 2
        model: list.store.recordings
        currentIndex: list.store.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: RecordingRow {
            width: view.width
            c: list.c
            app: list.app
            store: list.store
            marks: list.marks
        }
    }

    AppEmpty {
        anchors.centerIn: parent
        room: parent.width - 48
        c: list.c
        size: 12
        visible: list.store.loaded && !list.store.recordings.length || list.store.error !== ""
        danger: list.store.error !== ""
        title: list.store.error ? "" : "No recordings yet."
        text: list.store.error || "Space starts one; it goes on with the window closed."
    }
}
