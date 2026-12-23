import QtQuick
import QtQuick.Effects
import qs
import qs.kit

// The left side of a task's page: the steps the user does themselves (UserSteps), then its note, written in where it
// shows (NoteWrite, the kit's Markdown editor, #5003: a click on a box ticks it, ⌘ and a click on a #number opens that
// task), then the tasks inside it (InnerList), each a row to open and drag, and a line to add one, then its
// attachments (Attachments, #3894). A long note shows its first lines only, fading out, so the tasks inside stay on the
// screen (#4086): Show more (a click on the fade, or Space) opens it whole, Show less closes it; each task's choice is
// kept for the session, and writing in a folded note opens it.
// The steps scroll with the note in this one column (Jari, #4944): under the page's heading they were a part of their
// own that never scrolled, so many steps or long commands left the note a strip under them.
Flickable {
    id: view
    required property var c
    property var toast: null
    readonly property alias attachments: files
    readonly property alias innerList: innerList
    readonly property alias noteWrite: noteText
    property var task: ({})
    property var inner: []
    property var states: ({})
    property var tasks: []            // the window's: a #N's title in a tip (#4170)
    signal openNumber(int n)
    signal openTask(var task)
    signal copyNumber(var task)
    signal addInside()
    signal doInner(var task)        // a task inside's Do task (InnerList, #4461)
    readonly property bool dragging: innerList.dragging     // a task inside is dragged: the reads wait (Reads.held)
    signal moveInside(var task, var where, var failed)
    signal leaveNote()                  // Esc in the note: the keys back to the page
    signal swapPane()                   // ⇧Tab off an indented list line: to Claude's side (NoteWrite.backtab, #5159)
    signal noteWritten(string id, string text)
    signal noteLeft(string id, string before, string text)
    signal tickStep(int k, bool on)     // a step of the user's own ticked or opened again (UserSteps, #4205)
    signal runStep(int k)               // its command run in a terminal (#4492)

    // Lines a long note shows before Show more: about half a 1400×900 window, so what is under it stays in sight
    readonly property int foldLines: 18
    readonly property real foldHeight: Math.round(foldLines * c.textSize * 1.35 * 1.06)
    readonly property real fade: 72
    // The tasks whose note is open whole, by id, while the window lives (#4086)
    property var opened: ({})
    readonly property bool isLong: noteText.implicitHeight > foldHeight + fade / 2
    readonly property bool folded: isLong && !opened[task.id || ""]
    function toggleMore(open) {
        if (!isLong || (open && !folded)) return
        const o = Object.assign({}, opened)
        if (o[task.id]) delete o[task.id]; else o[task.id] = true
        opened = o
        // Closed again, the page may be scrolled past its new end
        Qt.callLater(view.returnToBounds)
    }

    contentHeight: col.implicitHeight + 40
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    TouchScroll { view: view }          // the touchpad as the other apps scroll (kit/Scroll.js); a wheel is Qt's own

    // Another task starts at its top, its steps first
    readonly property string taskId: task.id || ""
    onTaskIdChanged: contentY = 0

    // The cursor kept in sight as it moves in the note or the note grows under it (NoteWrite's caretMoved). A note only
    // read in tells its cursor's place too, at the start: followed before the column had its height, it left a task's
    // own window scrolled past the steps (#5851)
    function follow(top, bottom) {
        if (!noteText.focused && noteText.cursor === 0) return
        const y = noteText.mapToItem(col, 0, top).y, end = noteText.mapToItem(col, 0, bottom).y
        if (y < contentY + 12) contentY = Math.max(0, y - 12)
        else if (end > contentY + height - 24) contentY = Math.min(Math.max(0, contentHeight - height), end - height + 24)
    }

    Column {
        id: col
        width: view.width
        spacing: 28

        // What the user does themselves before its Done (lib/steps.py, #4205): commands to copy, boxes to tick. First,
        // so a long note doesn't push them out of sight; hidden when there are none
        UserSteps {
            width: parent.width
            c: view.c
            headGap: 0
            steps: view.task.steps || []
            onTick: (k, on) => view.tickStep(k, on)
            onRun: k => view.runStep(k)
        }

        Column {
            width: parent.width
            spacing: 12
            // The note's own heading; beside it while it is written in, whether it is saved, and with a conflict its two
            // ways out
            Item {
                width: parent.width
                height: Math.max(heading.height, conflictRow.visible ? conflictRow.height : 0)
                Text {
                    id: heading
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Note"
                    font.family: view.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: view.c.title
                }
                Text {
                    anchors.left: heading.right; anchors.leftMargin: 12
                    anchors.right: conflictRow.visible ? conflictRow.left : parent.right; anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    visible: noteText.focused || noteText.conflicted || noteText.busy
                    elide: Text.ElideRight
                    text: noteText.conflicted ? "Changed meanwhile, in lines you changed too" : noteText.status
                    font.family: view.c.font; font.pixelSize: Theme.size.small
                    color: noteText.conflicted ? view.c.danger : view.c.faint
                }
                Row {
                    id: conflictRow
                    visible: noteText.conflicted
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    AppButton { c: view.c; quiet: true; label: "Keep theirs"; onClicked: noteText.keepTheirs() }
                    AppButton { c: view.c; strong: true; glyph: "save"; label: "Keep mine"; onClicked: noteText.keepMine() }
                }
            }
            // Folded, it is cut at foldHeight and fades out through a mask (the window's background may be translucent,
            // so no overlay); else not cut, so the format bar may stand over its first line
            Item {
                id: noteBox
                width: parent.width
                height: view.folded ? view.foldHeight : noteText.implicitHeight
                clip: view.folded
                layer.enabled: view.folded
                layer.effect: MultiEffect {
                    maskEnabled: true
                    maskSource: foldMask
                    maskThresholdMin: 0.5
                    maskSpreadAtMin: 1.0
                }
                NoteWrite {
                    id: noteText
                    width: parent.width
                    c: view.c
                    task: view.task
                    tasks: view.tasks
                    attachments: files
                    onLeftNote: (id, before, text) => view.noteLeft(id, before, text)
                    onFocusedChanged: if (focused) view.toggleMore(true)       // written in: open whole
                    onDone: view.leaveNote()
                    onSwapPane: view.swapPane()
                    onMessage: (text, danger) => { if (view.toast) view.toast.show(text, { danger: danger }) }
                    onWritten: (id, text) => view.noteWritten(id, text)
                    onOpenNumber: n => view.openNumber(n)
                    onCaretMoved: (top, bottom) => view.follow(top, bottom)
                }
                // No note yet: where it would be, a line saying how one comes
                Text {
                    visible: noteText.empty && !noteText.focused
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "No note yet. Write one here (e), or Create plan writes one with you."
                    font.family: view.c.font; font.pixelSize: Theme.size.text
                    color: view.c.faint
                    TapHandler { onTapped: noteText.write() }
                }
                // A click on the faded lines opens the note, as Show more
                Item {
                    visible: view.folded
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    height: view.fade
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: view.toggleMore() }
                }
            }
            // The fade's mask: opaque, then down to nothing over the last lines
            Item {
                id: foldMask
                visible: false
                layer.enabled: true
                width: noteBox.width; height: noteBox.height
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        GradientStop { position: 0; color: "white" }
                        GradientStop { position: Math.max(0, 1 - view.fade / Math.max(1, foldMask.height)); color: "white" }
                        GradientStop { position: 1; color: "transparent" }
                    }
                }
            }
            Text {
                visible: view.isLong
                text: view.folded ? "Show more" : "Show less"
                font.family: view.c.font; font.pixelSize: Theme.size.body
                color: moreHover.hovered ? view.c.accent : view.c.dim
                HoverHandler { id: moreHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: view.toggleMore() }
            }
        }

        // The tasks inside it, a drag ordering them (#4095)
        InnerList {
            id: innerList
            width: parent.width
            c: view.c
            owner: view.task.id || ""
            scroller: view
            inner: view.inner
            states: view.states
            onOpenTask: t => view.openTask(t)
            onCopyNumber: t => view.copyNumber(t)
            onOpenNumber: n => view.openNumber(n)
            onAddInside: view.addInside()
            onDoTask: t => view.doInner(t)
            onMove: (t, where, failed) => view.moveInside(t, where, failed)
        }

        Attachments {
            id: files
            width: parent.width
            c: view.c
            toast: view.toast
            taskId: view.task.id || ""
            task: view.task
        }
    }
}
