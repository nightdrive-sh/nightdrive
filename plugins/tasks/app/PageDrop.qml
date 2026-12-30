import QtQuick
import qs
import "FileUrl.js" as FileUrl

// What is dropped on a task's page (TaskPage), by where it is let go.
// Wide: files on the note's side are attached to the task (#3894). Claude's side is the thread's own (ClaudeFileDrop):
// they go with the message there, and only that side lights up (#4954: this area over the whole page took them all).
// Narrow, where the note and the conversation take turns, this takes the whole page: on the note files are attached; on
// the conversation files and text go into the message, anywhere on it (#4436). The switch is both sides' (#6349), as no
// key can be pressed during a drag: held on Note or Claude it turns the page to it, and let go there it goes to that
// side. A drag that leaves or is cancelled puts the page back as it was; a drop leaves the side it went to.
// One area for all of it, not one on the switch and one on each side: a page turned under a pointer that holds still
// sends no event, so an area just shown wouldn't know of the drag, nor the one just hidden that it had left.
Item {
    id: root
    required property var page           // TaskPage: pane, wide, field, resumeField
    required property var thread         // its Thread: takeFiles, insertText
    required property Item note          // its NoteView: attachments
    required property var panes          // the switch (AppSegments)
    property bool blocked: false         // a panel over the page: the drop isn't the page's
    anchors.fill: parent

    readonly property bool narrow: !page.wide
    // Without a place to keep a message's files they are the task's, whichever side shows
    readonly property bool threadKeeps: !!thread.pasteCli && thread.pasteWhere.length > 0

    property int side: -1                // where it would go now: 0 the note, 1 the message, -1 nowhere
    property bool onSwitch: false
    property bool files: false           // what is held: files, else text
    property var before: null            // the page as it was before the drag turned it: { id, pane, field }

    function switchPart(d) {
        const p = area.mapToItem(panes, d.x, d.y)
        // A little room around it: it is a small target
        if (!panes.visible || p.x < -10 || p.y < -10 || p.x >= panes.width + 10 || p.y >= panes.height + 10) return -1
        return panes.partAt(p.x)
    }
    function place(d) {
        const part = narrow ? switchPart(d) : -1
        const to = part >= 0 ? part : narrow ? page.pane : 0
        onSwitch = part >= 0
        side = to === 1 ? (files && !threadKeeps ? 0 : 1) : files ? 0 : -1      // the note takes no text
        if (part >= 0 && part !== page.pane) {
            if (!dwell.running || dwell.to !== part) { dwell.to = part; dwell.restart() }
        } else dwell.stop()
        d.accepted = side >= 0
    }
    Timer {
        id: dwell
        property int to: 0
        interval: 500
        onTriggered: if (area.containsDrag) root.turn(to)
    }
    function turn(to) {
        if (!before) before = { id: page.task.id, pane: page.pane, field: page.field }
        page.pane = to
    }
    function clear() { dwell.stop(); side = -1; onSwitch = false }
    // Gone without a drop: the side that showed, and the keys in its field, which it lost as it was hidden
    function putBack() {
        const was = before
        clear()
        before = null
        if (!was || was.id !== page.task.id || page.pane === was.pane) return
        page.pane = was.pane
        if (narrow && was.field.where)
            page.resumeField({ where: was.field.where, cursor: was.field.cursor, note: null, noteCursor: was.field.noteCursor })
    }

    function attach(paths) { page.pane = 0; note.attachments.attach(paths) }
    // Let go on a side; false when that side doesn't take it
    function give(to, paths, text) {
        if (to === 1) {
            page.pane = 1               // first: a hidden field can't have the keys
            if (!paths.length) { thread.insertText(text.trim()); return true }
            if (thread.takeFiles(paths)) return true
        }
        if (!paths.length) return false
        attach(paths)
        return true
    }

    DropArea {
        id: area
        objectName: "pageDrop"          // tests find it by name
        anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom
        // Wide: up to the middle of the gap before the thread's column
        width: root.narrow ? parent.width : root.thread.x - 18
        enabled: !!root.page.task.id && !root.blocked
        // Only what can go somewhere: a web link dragged over the note would show "Drop to attach" and then do nothing
        onEntered: d => {
            root.files = FileUrl.paths(FileUrl.dropped(d)).length > 0
            if (!root.files && !(root.narrow && FileUrl.words(d))) { d.accepted = false; return }
            root.place(d)
            d.accepted = true           // refused here, it isn't asked again as it moves on to the switch
        }
        onPositionChanged: d => root.place(d)
        onExited: root.putBack()
        onDropped: d => {
            const paths = FileUrl.paths(FileUrl.dropped(d)), to = root.side
            if (to < 0 || !root.give(to, paths, FileUrl.words(d))) { root.putBack(); return }
            root.clear()
            root.before = null
            d.acceptProposedAction()
        }
    }

    // The frame around where it would go: the switch's part, else the side on show
    Rectangle {
        visible: area.containsDrag && root.side >= 0
        readonly property Item on: root.onSwitch ? root.panes : root.narrow && root.side === 1 ? root.thread : area
        readonly property int out: root.onSwitch ? 4 : on === area ? -8 : 0
        x: on.x - out; y: on.y - out; width: on.width + 2 * out; height: on.height + 2 * out
        radius: 12
        color: Qt.rgba(root.page.c.primary.r, root.page.c.primary.g, root.page.c.primary.b, root.onSwitch ? 0 : 0.08)
        border.color: root.page.c.primary; border.width: 2
        Rectangle {
            visible: !root.onSwitch
            anchors.centerIn: parent
            width: Math.min(words.implicitWidth + 36, parent.width - 24); height: words.implicitHeight + 20
            radius: 12
            color: root.page.c.solid
            Text {
                id: words
                anchors.centerIn: parent
                width: parent.width - 36
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.side === 1 ? "Drop into the message to Claude"
                    : "Drop to attach to " + (root.page.task.number ? "#" + root.page.task.number : "the task")
                      + (root.narrow && root.threadKeeps ? "\nHold on Claude above for its message" : "")
                font.family: root.page.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.medium
                color: root.page.c.primary
            }
        }
    }
}
