import QtQuick
import QtQuick.Effects
import qs
import qs.kit
import "kit/Markdown.js" as Markdown
import "Status.js" as Status

// The left side of a task's page: its note as Markdown (the kit's Markdown.js), whose checkboxes tick with a click and
// whose #numbers open that task, then the tasks inside it, each a row to open, and a line to add one, then its
// attachments (Attachments, #3894). A long note shows its first lines only, fading out, so the tasks inside stay on the
// screen (#4086): Show more (a click on the fade, or Space) opens it whole, Show less closes it; each task's choice is
// kept for the session. A right click on a web or email link opens the kit's link menu (Open Link, Copy URL, #4101).
Flickable {
    id: view
    required property var c
    property var toast: null
    readonly property alias attachments: files
    property var task: ({})
    property var inner: []
    property var states: ({})
    signal toggleBox(int k)
    signal openNumber(int n)
    signal openTask(var task)
    signal addInside()
    signal editNote()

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

    // A task's number in the text (#3174, not inside a word or a link) as a link to it
    function linked(html) {
        return html.replace(/(^|[\s(>])#(\d{1,6})\b(?![^<]*<\/a>)/g,
            (m, before, n) => `${before}<a href="task:${n}" style="color:${c.accent}; text-decoration:none">#${n}</a>`)
    }

    Column {
        id: col
        width: view.width
        spacing: 28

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
                    content: view.linked(Markdown.html(view.task.note || "", view.c))
                    lineHeight: 1.35
                    font.pixelSize: view.c.textSize
                    onLinkActivated: link => {
                        if (/^box:\d+$/.test(link)) view.toggleBox(+link.slice(4))
                        else if (/^task:\d+$/.test(link)) view.openNumber(+link.slice(5))
                        else Qt.openUrlExternally(link)
                    }
                    // A right click on a link: Open Link, Copy URL (#4101). Not on a box or a #number, the app's own
                    // links, which a menu would only offer to copy as box:3 or task:12
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: point => {
                            const link = noteText.linkAt(point.position.x, point.position.y)
                            if (link && !/^(box|task):/.test(link)) linkMenu.at(noteText, point.position)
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

        Column {
            width: parent.width
            spacing: 4
            Row {
                spacing: 10
                bottomPadding: 6
                Text {
                    text: "Tasks inside"
                    font.family: view.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: view.c.title
                }
                Text {
                    visible: view.inner.length > 0
                    text: view.inner.filter(t => t.done).length + "/" + view.inner.length
                    font.family: view.c.font; font.pixelSize: Theme.size.body
                    color: view.c.dim
                }
            }
            Repeater {
                model: view.inner
                delegate: Rectangle {
                    required property var modelData
                    readonly property var st: view.states[modelData.id] || { kind: "", last: "" }
                    width: col.width
                    height: 48
                    radius: 8
                    color: hover.hovered ? view.c.hover : "transparent"
                    StatusMark {
                        id: mark
                        c: view.c
                        x: 10; anchors.verticalCenter: parent.verticalCenter
                        kind: parent.st.kind
                        done: parent.modelData.done
                    }
                    NumberChip {
                        id: chip
                        c: view.c
                        anchors.left: mark.right; anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        number: parent.modelData.number || 0
                    }
                    Text {
                        anchors.left: chip.visible ? chip.right : mark.right; anchors.leftMargin: 10
                        anchors.right: parent.right; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: parent.modelData.title
                        elide: Text.ElideRight
                        font.family: view.c.font; font.pixelSize: Theme.size.text
                        font.strikeout: parent.modelData.done
                        color: parent.modelData.done ? view.c.dim : view.c.text
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: view.openTask(parent.modelData) }
                }
            }
            Text {
                topPadding: 6
                leftPadding: 12
                text: "+  Add a task inside (⇧N)"
                font.family: view.c.font; font.pixelSize: Theme.size.body
                color: addHover.hovered ? view.c.accent : view.c.dim
                HoverHandler { id: addHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: view.addInside() }
            }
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

    AppLinkMenu { id: linkMenu; c: view.c; onCopied: if (view.toast) view.toast.show("Copied") }
}
