import QtQuick
import qs.kit

// The open print's choices (material, copies, which model of a zip; infill, supports, the side down, size and mirror, #5403, #5493, #5494) and what they give: where the copies lie, the time
// and the filament. A choice shows at once; its layout comes from `show --copies` in a moment, and it is sliced once
// the keys have rested (`slice`, which also keeps the choices in the library). Only the latest choice counts: one made
// while another is sliced is sliced after it, and an answer for a print no longer open is dropped.
Item {
    id: draft
    required property var store
    property string printId: ""
    property var item: null                     // the command's latest answer for it: size, mesh, models, changes, estimate, tuned …
    property string material: ""
    property int copies: 1
    property string model: ""
    property var infill: null                   // a percentage, null: Forge's own (lib/choices.py)
    property string supports: "auto"            // auto, on, off
    property string down: "auto"                // the side on the bed: auto (Forge's own way), bottom, top, front …
    property var scalePercent: null            // its size, a percentage of its file's; null: the file's own
    property string mirror: "off"               // mirrored: off, x (left to right), y (front to back) (#5494)
    property var layout: null                   // { copies, bed: [x, y, z], brim, places: [[x, y]] }
    property string error: ""
    property bool touched: false                // a choice was made since it was opened
    readonly property int most: item ? item.max_copies : 1
    readonly property bool slicing: printId !== "" && error === "" && (rest.running || slicer.job !== null)
    // The estimate is of the choices on show
    readonly property bool fresh: item !== null && !!item.estimate && item.material === material
                                  && item.copies === copies && item.model === model
                                  && (item.infill === undefined ? null : item.infill) === infill
                                  && (item.supports || "auto") === supports && (item.down || "auto") === down
                                  && (item.scale === undefined ? null : item.scale) === scalePercent
                                  && (item.mirror || "off") === mirror

    function open(id) {
        rest.stop()
        printId = id
        error = ""
        touched = false
        layout = null
        take(store.find(id))                    // the library's row, so the page has its words at once
        if (!id) return
        looker.run(["show", id, "--json"], (d, e) => {
            if (printId !== id) return
            if (!d) { error = store.clean(e); return }
            if (touched) { item = d; lay(); return }       // a key came first: its choice stays, and is sliced already
            take(d)
            if (!d.estimate) slice()
        })
    }
    // An answer that is still of the choices on show, or the first one
    function take(d) {
        item = d
        if (!d) return
        material = d.material; copies = d.copies; model = d.model
        infill = d.infill === undefined ? null : d.infill; supports = d.supports || "auto"; down = d.down || "auto"
        scalePercent = d.scale === undefined ? null : d.scale
        mirror = d.mirror || "off"
        if (d.layout) layout = d.layout
    }

    function setMaterial(id) { if (item && id !== material) { touched = true; material = id; rest.restart() } }
    function stepMaterial(by) {
        const ms = store.materials, i = ms.findIndex(m => m.id === material)
        if (ms.length) setMaterial(ms[Math.max(0, Math.min(ms.length - 1, i + by))].id)
    }
    function setCopies(n) {
        if (!item || n < 1 || n > most || n === copies) return
        touched = true
        copies = n
        lay()
        rest.restart()
    }
    function setInfill(v) { if (item && v !== infill) { touched = true; infill = v; rest.restart() } }
    function setSupports(v) { if (item && v !== supports) { touched = true; supports = v; rest.restart() } }
    // Another side down is another shape, as another model is: how many fit is known once it is sliced
    function setDown(v) { if (item && v !== down) { touched = true; down = v; rest.stop(); slice() } }
    function setScale(v) { if (item && v !== scalePercent) { touched = true; scalePercent = v; rest.stop(); slice() } }
    function setMirror(v) { if (item && v !== mirror) { touched = true; mirror = v; rest.stop(); slice() } }
    // Another model is another shape: how many of it fit is known only once it is read, so it is sliced at once
    // and a side down or size of the one before isn't one of it: Forge's own way and the file's size again
    function setModel(name) { if (item && name !== model) { touched = true; model = name; down = "auto"; scalePercent = null; rest.stop(); slice() } }

    // Sliced again with the choices on show, after a change made elsewhere: a material's values (MaterialPanel), a setting
    // of its own given back (TunedList), Claude's accept (#5491). The answer brings its settings too
    function sliceAgain() { if (item) { rest.stop(); slice() } }

    function lay() {
        if (looker.job) return                  // the answer on its way asks again if it is of an older number
        const id = printId, n = copies
        looker.run(["show", id, "--copies", String(n), "--json"], d => {
            if (printId !== id) return
            if (d && n === copies && d.model === model) layout = d.layout
            else if (d && n !== copies) Qt.callLater(lay)
        })
    }

    property bool again: false
    function slice() {
        error = ""
        if (slicer.job) { again = true; return }
        const id = printId, m = material, n = copies, which = model, chosen = own()
        const other = item && which !== item.model
        slicer.run(["slice", id, "--material", m].concat(other ? ["--model=" + which] : ["--copies", String(n)], chosen, ["--json"]), (d, e) => {
            store.refresh()
            const more = again
            again = false
            if (printId !== id) { if (more) slice(); return }
            if (material !== m || copies !== n || model !== which || JSON.stringify(own()) !== JSON.stringify(chosen)) {
                if (d) { item = d; copies = Math.min(copies, d.max_copies) }
                if (more) slice()               // else the choice's own rest is still running
            }
            else if (d) take(d)
            else error = store.clean(e)
        })
    }
    Timer { id: rest; interval: 450; onTriggered: draft.slice() }

    // What `print` is given, so what is printed is what is on show, sliced yet or not. --model=: a model's file name may
    // start with "-", which argparse would take for an option (#4790)
    readonly property var args: ["--material", material, "--copies", String(copies), "--model=" + model].concat(own())
    // A plate of several models has none of these: each model on it keeps its own
    function own() {
        return item && item.parts && item.parts.length ? []
            : ["--infill", infill === null ? "auto" : String(infill), "--supports", supports, "--down", down,
               "--scale", scalePercent === null ? "auto" : String(scalePercent), "--mirror", mirror]
    }

    AppCli { id: looker; command: draft.store.command; failure: draft.store.failure }
    AppCli { id: slicer; command: draft.store.command; failure: draft.store.failure }
}
