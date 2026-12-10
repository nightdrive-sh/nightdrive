import QtQuick
import QtQuick.Effects
import qs
import qs.kit
import "kit/Markdown.js" as Markdown
import "Status.js" as Status

// The left side of a task's page: the steps the user does themselves (UserSteps), then its note as Markdown (the kit's Markdown.js), whose checkboxes tick with a click and
// whose #numbers open that task (a right click copies one), then the tasks inside it (InnerList), each a row to open and drag, and a line to add one, then its
// attachments (Attachments, #3894). A long note shows its first lines only, fading out, so the tasks inside stay on the
// screen (#4086): Show more (a click on the fade, or Space) opens it whole, Show less closes it; each task's choice is
// kept for the session. A right click on a web or email link opens the kit's link menu (Open Link, Copy URL, #4101).
// The steps scroll with the note in this one column (Jari, #4944): under the page's heading they were a part of their
// own that never scrolled, so many steps or long commands left the note a strip under them.
Flickable {
    id: view
    required property var c
    property var toast: null
    readonly property alias attachments: files
    readonly property alias innerList: innerList
    property var task: ({})
    property var inner: []
    property var states: ({})
    property var tasks: []            // the window's: a #N's title in a tip (#4170)
    signal toggleBox(int k)
    signal openNumber(int n)
    signal openTask(var task)
    signal copyNumber(var task)
    signal addInside()
    signal doInner(var task)        // a task inside's Do task (InnerList, #4461)
    readonly property bool dragging: innerList.dragging     // a task inside is dragged: the reads wait (Reads.held)
    signal moveInside(var task, var where, var failed)
    signal editNote()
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
    function toggleMore() {
        if (!isLong) return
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

    // The note's HTML, made again only when its text (or the theme) changes (#4769): the task is a new object after
    // every read of the lists, but a string property tells of a change only when the string is another
    readonly property string noteSource: task.note || ""
    readonly property string noteHtml: linked(Markdown.html(noteSource, c))

    // A task's number in the text (#3174, not inside a word or a link) as a link to it
    function linked(html) {
        return html.replace(/(^|[\s(>])#(\d{1,6})\b(?![^<]*<\/a>)/g,
            (m, before, n) => `${before}<a href="ref:%23${n}" style="color:${c.accent}; text-decoration:none">#${n}</a>`)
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
            done: !!view.task.done
            onTick: (k, on) => view.tickStep(k, on)
            onRun: k => view.runStep(k)
        }

        Column {
            width: parent.width
            spacing: 12
            // The note's own heading: Edit (e) writes it as Markdown (NoteEdit)
            Row {
                spacing: 12
                Text {
                    text: "Note"
                    font.family: view.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: view.c.title
                }
                Text {
                    text: "Edit"
                    font.family: view.c.font; font.pixelSize: Theme.size.body
                    color: editHover.hovered ? view.c.accent : view.c.dim
                    HoverHandler { id: editHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: view.editNote() }
                }
            }
            // Selectable (AppText, #3936): a click on a link or a box still acts, a drag selects. Folded, it is cut at
            // foldHeight and fades out through a mask (the window's background may be translucent, so no overlay)
            Item {
                id: noteBox
                width: parent.width
                visible: (view.task.note || "") !== ""
                height: view.folded ? view.foldHeight : noteText.implicitHeight
                clip: true
                layer.enabled: view.folded
                layer.effect: MultiEffect {
                    maskEnabled: true
                    maskSource: foldMask
                    maskThresholdMin: 0.5
                    maskSpreadAtMin: 1.0
                }
                AppText {
                    id: noteText
                    width: parent.width
                    c: view.c
                    rich: true
                    content: view.noteHtml
                    lineHeight: 1.35
                    font.pixelSize: view.c.textSize
                    // A #number's title, when the pointer rests on it (#4170)
                    linkTip: link => /^ref:%23\d+$/.test(link)
                                     ? (view.tasks.find(t => t.number === +link.slice(7)) || {}).title || "" : ""
                    onLinkActivated: link => {
                        if (/^box:\d+$/.test(link)) view.toggleBox(+link.slice(4))
                        else if (/^ref:%23\d+$/.test(link)) view.openNumber(+link.slice(7))
                        else Qt.openUrlExternally(link)
                    }
                    // A right click on a link: Open Link, Copy URL (#4101); on a #number a copy of it, as in the
                    // thread (a ref: link, AppLinkMenu, #4148). Not on a box, which a menu would only copy as box:3
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: point => {
                            const link = noteText.linkAt(point.position.x, point.position.y)
                            if (link && !/^box:/.test(link)) linkMenu.at(noteText, point.position)
                        }
                    }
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
            Text {
                visible: (view.task.note || "") === ""
                width: parent.width
                wrapMode: Text.WordWrap
                text: "No note yet. Write one (e), or Create plan writes one with you."
                font.family: view.c.font; font.pixelSize: view.c.textSize
                color: view.c.faint
                TapHandler { onTapped: view.editNote() }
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

    AppLinkMenu { id: linkMenu; c: view.c; onCopied: what => { if (view.toast) view.toast.show(what ? "Copied " + what : "Copied") } }
}
