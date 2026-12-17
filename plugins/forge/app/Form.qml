import QtQuick
import qs.kit

// The template being filled in (#4586): its fields as typed, and the model they give (`make --preview`), made again once
// the keys have rested. Only the latest fields count: those typed while a model is made are made after it, and an answer
// for a template no longer open is dropped. Its print is `make`'s, or `change`'s for one made from a template before. A
// template of the user's own (#4626) may change while it is open, as Claude designs it: the fields and the model follow.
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
        reader.run(["templates", "--json"], (d, e) => {
            if (d) {
                // The same again is no new list: its rows stay as they are
                if (JSON.stringify(d.templates) !== JSON.stringify(templates)) templates = d.templates
                ready = d.ready
                follow()
            }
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
    // The open one as it is now. What was typed stays in a field, unless the field's own value is another one: that is what
    // was asked of Claude. One in the trash stays open as it was
    function follow() {
        const t = template && !printId && templates.find(x => x.id === template.id)
        if (!t || t.sha256 === template.sha256 && t.name === template.name && t.error === template.error) return
        const v = {}
        for (const f of t.fields) {
            const was = template.fields.find(x => x.id === f.id && x.kind === f.kind)
            v[f.id] = was && was.default === f.default && values[f.id] !== undefined ? values[f.id] : String(f.default)
        }
        error = ""
        template = t; values = v
        make()
    }
    // Nothing yet: what is written to Claude makes one (Designs)
    function blank() { rest.stop(); template = null; printId = ""; values = {}; made = null; error = "" }
    // What the user typed in place of the template's own values, as Claude is told it
    readonly property var typed: template ? template.fields.filter(f => values[f.id] !== String(f.default)).map(f => f.id + "=" + values[f.id]) : []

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
        // Nothing to make yet, or it was broken by hand
        if (template.error) { made = null; error = template.empty ? "" : store.clean(template.error); return }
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

    // Of its own: make() waits for the maker's answer, and would wait for this one's
    AppCli { id: reader; command: form.store.command; failure: form.store.failure }
    AppCli { id: maker; command: form.store.command; failure: form.store.failure }
}
