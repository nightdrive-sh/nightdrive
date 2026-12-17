import QtQuick

// Templates of the user's own (#4626): begun with what is written to Claude, as new or as a copy of the open one, and
// renamed or put in the trash. The conversation is DesignPane's, and the model Form's, which reads the template again while
// Claude may be changing it.
Item {
    id: designs
    required property var app               // the window: openTemplate(), closeTemplate(), templateOpen
    required property var store
    required property var form
    required property var toast
    required property var prompt            // an AppPrompt
    property bool shown: false              // Claude beside the model
    property bool beginning: false          // the folder is being made

    readonly property bool open: app.view === "templates" && app.templateOpen
    readonly property bool own: !!form.template && form.template.own && !form.printId
    // A print is changed by its fields alone: it keeps the template it was made from
    readonly property bool can: open && !form.printId
    readonly property string id: own ? form.template.id : ""
    readonly property string folder: own ? form.template.path.replace(/\/[^\/]*$/, "") : ""

    Timer { interval: 2500; repeat: true; running: designs.open && designs.own; onTriggered: designs.form.read() }

    // What is written while there is none of the user's own: one is made, and then(id) once it is open
    function begin(text, then, failed) {
        if (beginning) return
        beginning = true
        const from = form.template, typed = form.values
        const args = from ? ["design", "new", "--from", from.id] : ["design", "new", "-"]
        store.act(args, d => form.read(() => {
            beginning = false
            app.openTemplate(d.id, null)
            if (from) for (const f in typed) form.set(f, typed[f])          // the sizes it was asked about
            then(d.id)
        }), () => { beginning = false; failed() }, from ? "" : text)
    }

    function rename(t) {
        if (t && t.own) prompt.ask("New name", t.name, name => {
            if (name && name !== t.name) store.act(["design", "rename", "--", t.id, name], d => {
                form.read()
                toast.show("Renamed to " + d.name, { action: "Undo", run: () => store.act(["design", "rename", "--", t.id, d.was], () => form.read()) })
            })
        })
    }
    function trash(t) {
        if (t && t.own) store.act(["design", "trash", t.id], d => {
            if (id === t.id && open) app.closeTemplate()
            form.read()
            toast.show("Moved " + d.name + " to the trash", { action: "Undo", run: () => store.act(["restore", d.trashed], () => form.read()) })
        })
    }
}
