import QtQuick
import qs.kit

// A right click on a material's row on a print's page (#5526), or Menu / ⇧F10 there for the one picked: Edit values…
// (MaterialPanel, as ⇧M), Duplicate, Rename and Delete (the user's own only: Forge's PLA and PETG can't be), and Reset
// to default. Each is `nightforge material …` (lib/materials.py, #5525). Duplicate asks the copy's name ("PLA copy"),
// then opens its values; Delete asks first and says how many prints go back to its base.
Item {
    id: root
    required property var app               // the window: look, toList()
    required property var store
    required property var draft             // the open print's choices: a material deleted under it moves to its base
    required property var prompt            // AppPrompt: a copy's name, a new name
    required property var panel             // MaterialPanel
    required property var toast
    required property Item behind           // under the question, as the window's other panels

    property var m: null                    // tuning.material_info of the row: { id, name, base, custom, changed … }
    readonly property bool shown: menu.shown || ask.visible

    // row: the row clicked (or the list, from a key), pos the click in its coordinates
    function at(row, id, pos) {
        m = store.materials.find(x => x.id === id) || null
        if (!m) return
        spot.parent = row
        spot.x = pos.x - 24                 // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.open(spot, items())
    }
    function items() {
        return [{ id: "edit", text: "Edit values…", glyph: "sliders-horizontal", keys: "⇧M" },
                { id: "duplicate", text: "Duplicate", glyph: "copy", line: true }]
            .concat(m.custom ? [{ id: "rename", text: "Rename", glyph: "pencil" },
                                { id: "delete", text: "Delete", glyph: "trash-2", note: users(m.id) }] : [],
                    [{ id: "reset", text: "Reset to default", glyph: "rotate-ccw", line: true,
                       note: m.changed.length ? (m.custom ? "As " + store.materialName(m.base) + "'s profile has it" : "As its profile has it")
                                              : "It has no values of yours" }])
    }
    function run(item) {
        switch (item.id) {
        case "edit": panel.open(m.id); break
        case "duplicate": duplicate(m); break
        case "rename": rename(m); break
        case "delete": ask.visible = true; break
        case "reset": reset(m); break
        }
    }

    // The prints in it here, whose material goes back to its base when it is deleted
    function count(id) { return store.prints.filter(p => p.material === id).length }
    function users(id) {
        const n = count(id)
        return n === 0 ? "No print is in it" : (n === 1 ? "1 print goes" : n + " prints go") + " back to " + store.materialName(m.base)
    }
    // "PLA copy", or "PLA copy 2" when that is taken: a name no material has (the command refuses one)
    function copyName(name) {
        const taken = store.materials.map(x => x.name.toLowerCase())
        let out = name + " copy", n = 2
        while (taken.indexOf(out.toLowerCase()) >= 0) out = name + " copy " + n++
        return out
    }

    function duplicate(src) {
        prompt.ask("Name of the copy", copyName(src.name), name => {
            if (!name) return
            store.act(["material", "new", "--from", src.id, "--", name], d => {
                store.readMaterials()
                toast.show(d.name + " made from " + src.name)
                panel.open(d.id, d)         // its values next, from the answer: the list is still being read
            })
        })
    }
    function rename(src) {
        prompt.ask("New name", src.name, name => {
            if (!name || name === src.name) return
            store.act(["material", "rename", src.id, "--", name], d => {
                store.readMaterials()
                toast.show("Renamed to " + d.name, { action: "Undo", run: () => store.act(["material", "rename", src.id, "--", src.name], () => store.readMaterials()) })
            })
        })
    }
    function remove(src) {
        store.act(["material", "delete", src.id], d => {
            store.readMaterials()
            // The open print's own material gone: its page goes on in the base, as the command moved it
            if (draft.material === src.id) draft.setMaterial(d.base)
            toast.show(d.name + " deleted" + (d.moved.length ? ": " + (d.moved.length === 1 ? "1 print" : d.moved.length + " prints") + " back in " + store.materialName(d.base) : ""))
        })
    }
    function reset(src) {
        if (!src.changed.length) { toast.show(src.name + " is as its profile has it"); return }
        store.act(["material", "reset", src.id], d => {
            store.readMaterials()
            toast.show(src.name + " is as its profile has it")
            if (d.changed.length && draft.material === src.id) draft.sliceAgain()
        })
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.app.look
        search: false
        menuWidth: 280
        onPicked: item => root.run(item)
    }
    AppConfirm {
        id: ask
        visible: false
        behind: root.behind
        c: root.app.look
        question: root.m ? "Delete " + root.m.name + "?" : ""
        detail: !root.m ? "" : root.count(root.m.id) ? root.users(root.m.id) + ", with their own values kept. Its values go with it."
                                                    : "No print is in it. Its values go with it."
        onAnswered: ok => { visible = false; if (ok) root.remove(root.m) }
    }
}
