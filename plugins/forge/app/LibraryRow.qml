import QtQuick
import qs
import qs.kit

// A print in the library: its picture, its name and what it was last set to (copies, time), and at the right its material
// and how it went the last time. In a narrow window how it went comes under the name instead, and the material goes.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var app               // the window: where the keys are, openPrint()
    required property var store
    required property var marks             // LibraryMarks
    readonly property var p: modelData
    readonly property bool narrow: width < 480
    readonly property bool onPrinter: store.printing && store.printer.project === p.id
    // The last print's: its end is written by the watch (lib/watch.py), so one without is only known begun; one that
    // didn't come out right says how
    readonly property var how: {
        // Its own, or a later one on a plate with other models
        const plate = p.on_plate && !(p.last && p.last.at > p.on_plate.at) ? p.on_plate : null
        const last = plate || p.last
        const when = last ? Regional.relative(new Date(last.at * 1000)) + (plate ? " with others" : "") : ""
        if (onPrinter) return { glyph: "", text: (store.printer.state === "paused" ? "paused, " : "printing, ") + Math.round(store.printer.progress || 0) + " %", color: c.primary }
        if (!last) return { glyph: "", text: "not printed yet", color: c.faint }
        if (last.result === "done" && store.flaws[last.rating]) return { glyph: "", text: store.flaws[last.rating] + " " + when, color: c.dim }
        return last.result === "done" ? { glyph: "check", text: "printed " + when, color: c.ok }
             : last.result === "failed" ? { glyph: "x", text: "failed " + when, color: c.danger }
             : last.result === "stopped" ? { glyph: "x", text: "stopped " + when, color: c.dim }
             : { glyph: "", text: "sent to print " + when, color: c.dim }
    }

    implicitHeight: 64
    selected: p.id === store.picked
    active: !app.inSidebar
    checked: marks.has(p)
    TapHandler {
        acceptedModifiers: Qt.NoModifier
        onTapped: { row.app.inSidebar = false; row.app.openPrint(row.p.id) }
    }
    // Ctrl-click marks one, ⇧-click up to it (Ctrl+⇧: beside the marks before), as in Recorder and Files. Not ⌘-click,
    // which is Hyprland's window drag
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: {
            const m = point.modifiers
            if (m & Qt.ShiftModifier) row.marks.markTo(row.index, (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0)
            else if (m & Qt.ControlModifier) row.marks.toggleAt(row.index)
            else return
            row.app.inSidebar = false
            row.store.picked = row.p.id
        }
    }

    Rectangle {
        id: picture
        x: 10; anchors.verticalCenter: parent.verticalCenter
        width: 46; height: 46; radius: 8
        color: row.c.raised
        Image {
            id: image
            anchors.fill: parent; anchors.margins: 4
            source: row.p.picture ? "file://" + row.p.picture.split("/").map(encodeURIComponent).join("/") : ""
            sourceSize: Qt.size(128, 128)       // the file's 512 px, shown small, would shimmer and take the memory
            fillMode: Image.PreserveAspectFit; asynchronous: true; mipmap: true
        }
        Text {
            visible: image.status !== Image.Ready && image.status !== Image.Loading
            anchors.centerIn: parent
            text: Icons.g("box"); font.family: Icons.familyLight; font.pixelSize: 18; color: row.c.faint
        }
    }
    component How: Row {
        spacing: 5
        Text {
            visible: row.how.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: row.how.glyph ? Icons.g(row.how.glyph) : ""; font.family: Icons.family; font.pixelSize: 12; color: row.how.color
        }
        Text { text: row.how.text; font.family: row.c.font; font.pixelSize: Theme.size.small; color: row.how.color }
    }
    Column {
        anchors.left: picture.right; anchors.leftMargin: 14
        anchors.right: row.narrow ? parent.right : right.left; anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: row.p.name
            font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            color: row.c.title
        }
        Text {
            visible: !row.narrow
            width: parent.width
            elide: Text.ElideRight
            text: [row.store.amount(row.p, row.p.copies)].concat(row.p.estimate ? [row.store.duration(row.p.estimate.seconds)] : []).join("  ·  ")
            font.family: row.c.font; font.pixelSize: Theme.size.body
            color: row.c.dim
        }
        How { visible: row.narrow }
    }
    Column {
        id: right
        visible: !row.narrow
        anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            anchors.right: parent.right
            text: row.store.materialName(row.p.material)
            font.family: row.c.font; font.pixelSize: Theme.size.body; color: row.c.dim
        }
        How { anchors.right: parent.right }
    }
}
