import QtQuick
import qs
import qs.kit

// A recording in the list: its name, and a line with when it was made (the list's "when": Regional.relative), its length
// and whether it has been turned into text yet, or how far that is. Marked (#4128), it has the kit's checked bar.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var app                 // the window: the list's focus, open()
    required property var store
    required property var marks               // RecordingMarks
    readonly property var rec: modelData
    // A transcription under way shows how far it is ("Text 3/12"), one that failed says so
    readonly property var job: store.job(rec.name)
    readonly property string textState: !job ? (rec.transcript ? "Text" : "")
        : job.state === "failed" ? "Text failed" : job.state === "queued" ? "Text waits"
        : "Text " + job.done + "/" + (job.total || "…")

    implicitHeight: 56
    selected: rec.name === store.picked
    active: app.listFocused
    checked: marks.has(rec)
    TapHandler {
        acceptedModifiers: Qt.NoModifier
        onTapped: { row.store.picked = row.rec.name; row.app.open() }
    }
    // Ctrl-click marks or lets go of it, ⇧-click marks the rows from the picked one to it (Ctrl+⇧: beside the marks
    // before), as in Files. Not ⌘-click: ⌘ + a press is Hyprland's window drag. One handler for every modifier, as
    // acceptedModifiers wants them exact (Files' FileRow)
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: {
            const m = point.modifiers
            if (m & Qt.ShiftModifier) row.marks.markTo(row.index, (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0)
            else if (m & Qt.ControlModifier) row.marks.toggleAt(row.index)
            else return
            row.store.picked = row.rec.name
        }
    }

    Text {
        id: mark
        anchors.left: parent.left; anchors.leftMargin: 16      // with the list's c.pad: Tasks' indent (#3977)
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(row.checked ? "circle-check" : "audio-lines")     // marked: Files' tick
        font.family: Icons.family; font.pixelSize: 16
        color: row.selected || row.checked ? row.c.accent : row.c.dim
    }
    Column {
        anchors.left: mark.right; anchors.leftMargin: 12
        anchors.right: parent.right; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: row.rec.name
            font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            color: row.c.title
        }
        Text {
            width: parent.width
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: [Regional.relative(row.rec.modified), row.store.clock(row.rec.duration),
                   row.textState].filter(s => s).join("  ·  ")
            font.family: row.c.font; font.pixelSize: Theme.size.body
            color: row.checked ? Qt.lighter(row.c.dim, 1.3) : row.c.dim     // dim on the checked bar was faint (Files' FileRow)
        }
    }
}
