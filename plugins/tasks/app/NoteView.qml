import QtQuick
import qs
import qs.kit
import "kit/Markdown.js" as Markdown
import "Status.js" as Status

// The left side of a task's page: its note as Markdown (the kit's Markdown.js), whose checkboxes tick with a click and
// whose #numbers open that task, then the tasks inside it, each a row to open, and a line to add one, then its
// attachments (Attachments, #3894).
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
            // Selectable (AppText, #3936): a click on a link or a box still acts, a drag selects
            AppText {
                width: parent.width
                visible: (view.task.note || "") !== ""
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
}
