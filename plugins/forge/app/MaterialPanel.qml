import QtQuick
import qs
import qs.kit

// A material's values for every print in it (#5491): Edit values… in its row's menu on a print's page (MaterialMenu), or ⇧M there. Each
// field shows the value in effect; ⏎ saves those changed (`nightforge material set`, the user's own values in the shared
// settings), Reset to default takes them all back to the bundled profile's (`material reset`). The profiles themselves
// never change (⌘R there). A first layer not typed in follows its key by as much as that moves, as the command does.
AppPanel {
    id: p
    required property var store
    required property var toast
    property var material: null                 // tuning.material_info: { id, name, changed, settings: [{ key, label, unit, value, text, own, bundled_text … }] }
    property string problem: ""
    property bool saving: false
    signal saved()                              // the values changed: the open print is sliced again
    visible: false
    cardWidth: Math.min(560, parent ? parent.width - 32 : 560)
    spacing: 14

    // info: the material as a command just gave it (a copy made by MaterialMenu), before the list has been read again
    function open(id, info) {
        const m = info || store.materials.find(x => x.id === id)
        if (!m || visible) return
        problem = ""
        saving = false
        material = null                         // its fields made afresh: what was typed and cancelled is gone
        material = m
        visible = true
        Qt.callLater(() => { const f = fields.itemAt(0); if (f) { f.input.forceActiveFocus(); f.input.selectAll() } })
    }
    function close() { visible = false }
    function field(key) {
        for (let i = 0; i < fields.count; i++) if (fields.itemAt(i).row.key === key) return fields.itemAt(i)
        return null
    }

    function save() {
        if (saving || !material) return
        const words = []
        for (let i = 0; i < fields.count; i++) {
            const f = fields.itemAt(i), typed = f.text.trim()
            // Only what was typed: a first layer that followed its key stays following it, and one typed is kept
            // even at the value it showed, which pins it there as its key moves
            if (f.typed && (typed !== f.shown || f.row.key.endsWith("_first_layer"))) words.push(f.row.key, typed === "" ? "default" : typed)
        }
        if (!words.length) { close(); return }
        saving = true
        problem = ""
        store.act(["material", "set", material.id].concat(words), d => done(d, "Saved"), () => saving = false)
    }
    function reset() {
        if (saving || !material) return
        saving = true
        store.act(["material", "reset", material.id], d => done(d, material.name + " is as its profile has it"), () => saving = false)
    }
    function done(d, said) {
        saving = false
        store.readMaterials()
        close()
        if (d.changed.length) { toast.show(said + ": " + d.changed.map(c => c.label + " " + c.now).join(", ")); p.saved() }
    }
    // The command's own words, here rather than in a toast under the panel
    Connections { target: p.store; enabled: p.saving; function onFailed(text) { p.problem = text } }
    onOutsideTapped: close()
    Shortcut { sequences: ["Ctrl+R", "Meta+R"]; enabled: p.visible; onActivated: p.reset() }

    Text {
        text: p.material ? p.material.name : ""
        color: p.c.title; font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: "For every print in it. A value in the accent colour is yours, its profile's beside its name. Empty: the profile's."
        color: p.c.dim; font.family: p.c.font; font.pixelSize: Theme.size.small
    }
    Grid {
        id: grid
        width: parent.width
        columns: width < 420 ? 1 : 2
        columnSpacing: 12; rowSpacing: 10
        Repeater {
            id: fields
            model: p.material ? p.material.settings : []
            AppField {
                id: cell
                required property var modelData
                readonly property var row: modelData
                // As the field first shows it: a change is a text other than this
                readonly property string shown: row.text.replace(/\s.*$/, "")
                property bool typed: false
                width: (grid.width - (grid.columns - 1) * grid.columnSpacing) / grid.columns
                c: p.c
                label: row.label + (row.unit ? " (" + row.unit + ")" : "")
                // Yours: the profile's beside it; else what it takes
                hint: row.own ? "profile " + row.bundled_text.replace(/\s.*$/, "") : row.low + "–" + row.high
                text: shown
                input.color: row.own ? p.c.primary : p.c.text
                onAccepted: p.save(); onEscaped: p.close()
                input.onTextEdited: { cell.typed = true; p.follow(cell.row.key, cell.text) }
            }
        }
    }
    // A nozzle or bed typed moves its first layer along, unless that was typed too
    function follow(key, text) {
        const first = field(key + "_first_layer")
        const own = field(key)
        if (!first || first.typed) return
        const n = Number(text), was = Number(own.shown), was1 = Number(first.shown)
        if (text.trim() !== "" && !isNaN(n)) first.text = String(was1 + n - was)
    }
    AppNote {
        width: parent.width
        c: p.c
        text: p.problem
        onDismissed: p.problem = ""
    }
    Row {
        spacing: 8
        AppButton { c: p.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: p.saving ? "Saving…" : "Save"; cap: "⏎"; onClicked: p.save() }
        AppButton {
            c: p.c; large: true; panelAnswer: true; glyph: "rotate-ccw"; label: "Reset to default"
            enabled: !!p.material && p.material.changed.length > 0
            cap: "⌘R"
            onClicked: p.reset()
        }
        AppButton { c: p.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: p.close() }
    }
}
