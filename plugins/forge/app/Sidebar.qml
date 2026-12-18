import QtQuick
import QtQuick.Layouts
import qs.kit

// The sidebar: the library, the print while there is one, and at the foot the printer with its state. More printers
// will be more rows of the same bar (#4479). In a narrow window it takes the whole width while it shows.
AppSidebar {
    id: root
    required property var app
    required property var store
    title: "Forge"
    // The logo as Tasks' and the others' (#3977)
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    contentTop: titleBottom + (c.compact ? 16 : 26)
    bottomMargin: 0

    Repeater {
        model: root.app.views
        AppNavRow {
            required property var modelData
            c: root.c
            glyph: modelData.glyph
            label: modelData.label
            count: modelData.id === "printing" ? Math.round(root.store.printer.progress || 0) + " %"
                 : modelData.id === "templates" || modelData.id === "history" ? ""
                 : root.store.prints.length ? root.store.prints.length : ""
            countColor: modelData.id === "printing" ? root.c.primary : root.c.faint
            selected: root.app.view === modelData.id
            active: root.app.inSidebar
            onClicked: root.app.show(modelData.id)
        }
    }
    Item { Layout.fillHeight: true }
    foot: AppAccountBar {
        visible: root.store.printer.printer !== ""
        c: root.c
        current: 0
        labelRole: "label"
        accounts: [{ id: "printer", label: root.store.printer.printer + (root.store.printerWord ? "  ·  " + root.store.printerWord : "") }]
    }
}
