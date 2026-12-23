import QtQuick
import qs
import qs.kit
import "Rows.js" as Rows
import "Words.js" as Words

// The timeline's top: the view's name, where the page is now and how many photos, or how many are marked; at its right
// what can be done to those, a view's Empty, and the photos' size
AppPageHeader {
    id: root
    required property var grid
    required property var acts
    required property string view
    property bool sidebarShown: true
    property real room: width               // the window's: a narrow one drops the words, then the size's buttons
    signal sidebarAsked()

    readonly property int marks: grid.marks.count
    readonly property bool narrow: room < 640
    subtitle: {
        if (marks) return Words.photos(marks) + " marked"
        if (!grid.count) return ""
        if (acts.inTrash) return Words.photos(grid.count) + "  ·  deleted for good after 30 days here"
        const m = grid.lay.months[Rows.monthAt(grid.lay, grid.contentY + 60)]
        return (m ? Regional.format(m.key + "-01", "month") + "  ·  " : "") + Words.photos(grid.count)
    }
    AppHeaderButton { c: root.c; visible: !root.sidebarShown; glyph: "panel-left"; tip: "Sidebar"; keys: "Tab"; tipAlign: "right"; onClicked: root.sidebarAsked() }
    AppHeaderButton { c: root.c; visible: root.marks > 0 && !root.acts.inTrash; glyph: "folder-input"; tip: "Move to a folder"; keys: "m"; tipAlign: "right"; onClicked: root.acts.askMove() }
    AppHeaderButton { c: root.c; visible: root.marks > 0; glyph: "trash-2"; tip: root.acts.inTrash ? "Delete for good" : "Move to Trash"; keys: "d"; tipAlign: "right"; onClicked: root.acts.remove() }
    AppButton {
        c: root.c; large: true; compact: root.narrow
        visible: root.acts.inTrash && root.grid.count > 0
        glyph: "undo-2"; label: root.marks ? "Restore" : "Restore All"
        tip: root.narrow ? label : ""; keys: root.marks ? "u" : ""
        onClicked: root.acts.restore(root.marks ? root.grid.marks.rows() : root.grid.photos)
    }
    AppButton {
        c: root.c; large: true; compact: root.narrow
        visible: root.acts.canEmpty && !root.marks
        glyph: "trash-2"; label: "Empty"
        tip: root.acts.inTrash ? "Delete all for good" : "Move all to Trash"; keys: "⌘⇧⌫"
        onClicked: root.acts.empty()
    }
    // Marked or in the Trash, a narrow window has no room for these: ⌘+ ⌘− and a pinch do the same
    readonly property bool sizes: grid.count > 0 && !(room < 520 && (marks || acts.canEmpty))
    AppHeaderButton { c: root.c; visible: root.sizes; glyph: "minus"; tip: "Smaller"; keys: "⌘−"; tipAlign: "right"; onClicked: root.grid.zoom(-1) }
    SizeSlider { c: root.c; visible: root.sizes && root.room >= 520 && !(root.narrow && (root.marks || root.acts.canEmpty)); steps: root.grid.steps; step: root.grid.step; onPicked: n => root.grid.zoomTo(n) }
    AppHeaderButton { c: root.c; visible: root.sizes; glyph: "plus"; tip: "Larger"; keys: "⌘+"; tipAlign: "right"; onClicked: root.grid.zoom(1) }
}
