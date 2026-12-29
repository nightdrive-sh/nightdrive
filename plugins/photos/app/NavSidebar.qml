import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.kit
import "Words.js" as Words

// The sidebar: the timeline, the folders of ~/Pictures (one with folders in it has a chevron), those hidden from the
// timeline under a heading of their own, then Screenshots, Wallpapers and Trash. `rows` is what the keys go by.
AppSidebar {
    id: root
    required property var store
    required property var place             // Place.qml: what is unfolded
    property string view: ""                // the one shown
    signal picked(string view)
    signal menuAsked(string view, Item item, point at)
    signal newFolderAsked()
    property var cloud: null                // CloudWords.state; null without Photos Cloud
    signal cloudAsked()
    property var icloud: null               // ICloudWords.row; null while there is nothing to say of it
    signal icloudAsked()
    signal settingsAsked()
    titleItems: AppIconButton {
        anchors.verticalCenter: parent.verticalCenter
        visible: root.titleHovered
        implicitWidth: 22
        c: root.c
        glyph: "settings"; glyphColor: root.c.faint
        tip: "Settings"; keys: "⌘,"; tipAlign: "right"
        onClicked: root.settingsAsked()
    }
    foot: ColumnLayout {
        Layout.fillWidth: true
        spacing: 0
        CloudRow { Layout.fillWidth: true; c: root.c; state: root.icloud; onClicked: root.icloudAsked() }
        CloudRow { Layout.fillWidth: true; c: root.c; state: root.cloud; line: root.icloud === null; onClicked: root.cloudAsked() }
    }
    title: "Photos"

    // The library's folder as one would write it
    readonly property string where: { const h = Quickshell.env("HOME"), t = store.library; return t.startsWith(h + "/") ? "~" + t.slice(h.length) : t || "~/Pictures" }
    readonly property var own: store.folders.filter(f => f.kind === "folder")
    function parentOf(folder) { const i = folder.lastIndexOf("/"); return i < 0 ? "" : folder.slice(0, i) }
    // The folders in sight: those at the top, and those in an unfolded one
    function open(list) {
        const names = new Set(list.map(f => f.folder))
        const inSight = f => { const p = parentOf(f); return !names.has(p) || place.unfolded.includes(p) && inSight(p) }
        return list.filter(f => inSight(f.folder)).map(f => ({
            view: f.folder, label: f.name, glyph: "folder", count: f.count, hidden: f.hidden,
            depth: f.folder.split("/").filter((_, i, a) => i && names.has(a.slice(0, i).join("/"))).length,
            folds: list.some(k => parentOf(k.folder) === f.folder), unfolded: place.unfolded.includes(f.folder) }))
    }
    readonly property var shown: open(own.filter(f => !f.hidden))
    readonly property var hidden: open(own.filter(f => f.hidden))
    function special(name, glyph) {
        const f = store.folders.find(k => k.folder === name)
        return { view: name, label: name, glyph: glyph, count: f ? f.count : 0 }
    }
    readonly property var last: [special("Screenshots", "scan"), special("Wallpapers", "wallpaper"),
                                 { view: store.trash, label: "Trash", glyph: "trash-2", count: store.trashCount }]
    readonly property var rows: [{ view: "" }].concat(shown, place.hidden ? hidden : [], last)
    readonly property int index: rows.findIndex(r => r.view === view)
    // The unfolded state of the row the keys are on
    function fold(i) { const r = rows[i]; if (r && r.folds) { place.fold(r.view); return true } return false }

    // A drag's: the row under a point of the window, null between them, and the view that would take the photos
    property string dropView: "\u0000"
    function dropAt(pos) {
        if (!overRows(pos)) return null
        for (const list of [folders, others, places]) for (let i = 0; i < list.count; i++) {
            const r = list.itemAt(i)
            if (r && r.contains(r.mapFromItem(null, pos.x, pos.y))) return r.modelData
        }
        return top.contains(top.mapFromItem(null, pos.x, pos.y)) ? top.modelData : null
    }

    component Row: AppNavRow {
        id: row
        required property var modelData
        c: root.c
        glyph: modelData.glyph
        label: modelData.label
        count: modelData.count ? Words.number(modelData.count) : ""
        selected: root.view === modelData.view
        active: root.activeFocus
        dropTarget: root.dropView === modelData.view
        AppRightTap { onTapped: p => root.menuAsked(row.modelData.view, row, p.position) }
        opacity: modelData.hidden ? 0.65 : 1
        Layout.leftMargin: inset + (modelData.depth || 0) * 14
        onClicked: root.picked(modelData.view)
        // The chevron takes the room between the row's edge and its glyph
        Item {
            visible: row.modelData.folds === true
            x: -6; width: 20; height: parent.height
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g(row.modelData.unfolded ? "chevron-down" : "chevron-right")
                font.family: Icons.familyLight; font.pixelSize: 12
                color: chevron.hovered ? root.c.text : root.c.faint
            }
            HoverHandler { id: chevron; cursorShape: Qt.PointingHandCursor }
            TapHandler { gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: root.place.fold(row.modelData.view) }
        }
    }
    Row { id: top; modelData: ({ view: "", label: "Timeline", glyph: "images", count: root.store.timelineCount }) }
    AppNavSection { c: root.c; text: "Folders"; glyph: "plus"; tip: "New folder"; keys: "⌘⇧N"; onClicked: root.newFolderAsked() }
    Repeater { id: folders; model: root.shown; delegate: Row {} }
    AppNavSection {
        visible: root.hidden.length > 0
        c: root.c; text: "Hidden"; folds: true; open: root.place.hidden
        onToggled: root.place.hidden = !root.place.hidden
    }
    Repeater { id: others; model: root.place.hidden ? root.hidden : []; delegate: Row {} }
    Item { Layout.preferredHeight: 18 }
    Repeater { id: places; model: root.last; delegate: Row {} }
    Item { Layout.fillHeight: true }
}
