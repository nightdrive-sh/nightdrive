import QtQuick
import qs.kit

// The template being filled in (#4586): its fields as typed, and the model they give (`make --preview`), made again once
// the keys have rested. Only the latest fields count: those typed while a model is made are made after it, and an answer
// for a template no longer open is dropped. Its print is `make`'s, or `change`'s for one made from a template before.
Item {
    id: form
    required property var store
    property var templates: []                  // as `nightforge templates` gives them
    property bool ready: true                   // OpenSCAD is there
    property var template: null                 // the open one
    property string printId: ""                 // the print whose fields these are; "": a new one
    property var values: ({})                   // { field: as typed }
    property var made: null                     // the latest answer: { mesh, size, layout, name, values }
    property string error: ""
    property bool saving: false
    readonly property bool working: rest.running || maker.job !== null

    Component.onCompleted: read()               // so the first key on the templates finds them
    function read(then) {
        maker.run(["templates", "--json"], (d, e) => {
            if (d) { templates = d.templates; ready = d.ready }
            else error = store.clean(e)
            if (then) then()
        })
    }
    // p: a print of it, whose fields they are from here on; one made from a template of the user's own has its own copy of
    // it (its form). The same template again keeps what was typed
    function open(id, p) {
        const t = p && p.template.form || templates.find(x => x.id === id)
        if (!t) return false
        const of = p ? p.id : ""
        if (!template || template.id !== id || printId !== of || p) {
            const v = {}
            for (const f of t.fields) v[f.id] = String(p && p.template.values[f.id] !== undefined ? p.template.values[f.id] : f.default)
            made = null
            template = t; printId = of; values = v
        }
        make()
        return true
    }
    function set(id, text) {
        if (values[id] === text) return
        values = Object.assign({}, values, { [id]: text })
        rest.restart()
    }
    // A number one step up or down, within its limits
    function step(f, by) {
        const now = parseFloat(values[f.id].replace(",", "."))
        const n = isNaN(now) ? f.default : now + by * f.step
        set(f.id, String(Math.round(Math.max(f.min, Math.min(f.max, n)) * 100) / 100))
    }

    readonly property var fields: template ? template.fields.map(f => f.id + "=" + values[f.id]) : []
    property bool again: false
    function make() {
        rest.stop()
        if (!template) return
        if (maker.job) { again = true; return }
        const id = template.id, of = printId, asked = fields.join("\n")
        maker.run((of ? ["change", of] : ["make", id]).concat(fields, ["--preview", "--json"]), (d, e) => {
            const more = again
            again = false
            const still = template && template.id === id && printId === of
            if (still && fields.join("\n") === asked) {
                error = d ? "" : store.clean(e)
                if (d) made = d
            } else if (still && d) made = d       // on the way there: a moving model, not a still one
            if (more) make()
        })
    }
    Timer { id: rest; interval: 180; onTriggered: form.make() }

    // Into the library, with the fields as they are now, shown yet or not
    function save(then) {
        if (!template || saving) return
        saving = true
        const args = printId ? ["change", printId].concat(fields) : ["make", template.id].concat(fields)
        store.act(args, d => { saving = false; error = ""; then(d) }, () => saving = false)
    }

    AppCli { id: maker; command: form.store.command; failure: form.store.failure }
}
