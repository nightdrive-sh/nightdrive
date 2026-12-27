import QtQuick
import qs
import qs.kit

// More of a copy under way, on a click on its row (OpRow, OpLine): the file it is at, how much is done, how fast, from
// where and to where. Beside the sidebar's row, or over the line in a narrow window; fixed in width, long names and
// paths cut in the middle. A click on the row again, anywhere else, or Esc closes it, and the click elsewhere does its work too.
Item {
    id: root
    required property QtObject c
    required property var app
    property var job: null
    property Item at: null                // the row clicked
    readonly property bool shown: job !== null
    anchors.fill: parent
    visible: shown
    z: 50

    function turn(j, row) { if (job === j) close(); else { at = row; job = j } }
    function close() { job = null; at = null }
    // Its copy is over, or the rows went to another place
    readonly property var rows: app.ops.shown
    onRowsChanged: if (job && rows.indexOf(job) < 0) close()
    readonly property bool side: app.sidebarShown && !app.claudeCovers     // where the rows are
    onSideChanged: close()

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onPressed: e => {
            const over = item => item && item.contains(item.mapFromItem(root, e.x, e.y))
            if (!over(root.at)) root.close()
            e.accepted = false
        }
        onWheel: e => e.accepted = false
    }
    AppFloatCard {
        id: card
        c: root.c
        color: root.c.raised
        width: Math.min(340, root.width - 24)
        height: column.implicitHeight + 30
        x: root.side && root.at ? root.at.mapToItem(root, root.at.width, 0).x + root.c.inset + 8 : root.width - width - 12
        // Read again as the window's height or the rows change: mapToItem tells of no change itself
        y: { root.height; root.rows; const r = root.at; return !r ? 0 : Math.max(12, r.mapToItem(root, 0, root.side ? r.height : -8).y - height) }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        Column {
            id: column
            x: 16; y: 14; width: parent.width - 32
            spacing: 8
            OpText { c: root.c; width: parent.width; text: root.job ? root.job.title : ""; color: root.c.title; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium }
            AppProgress { c: root.c; width: parent.width; value: root.job ? root.job.value : 0; busy: root.shown && root.job.busy; ground: Qt.lighter(root.c.solid, 2.1) }
            OpText { c: root.c; width: parent.width; text: root.job ? root.job.status : "" }
            Item { width: 1; height: 2; visible: lines.count > 0 }
            Repeater {
                id: lines
                model: root.job ? root.job.details.length : 0      // the count: a new file changes a text, not the rows
                Item {
                    required property int index
                    readonly property var line: root.job && root.job.details[index] || ["", ""]
                    width: column.width; height: value.implicitHeight
                    OpText { c: root.c; text: parent.line[0]; color: root.c.faint }
                    OpText { id: value; c: root.c; x: 56; width: parent.width - x; text: parent.line[1] || " "; color: root.c.text; elide: Text.ElideMiddle }
                }
            }
            OpText { visible: text !== ""; c: root.c; width: parent.width; text: root.job ? root.job.note : ""; wrapMode: Text.WordWrap; elide: Text.ElideNone }
        }
    }
}
