import Quickshell

// What a page's rows are now and do. The rows themselves (name, icon, search words) are in pages/<id>.json; a page here
// says of each by its id how it stands and what changes it, through config/quickshell/prefs, the launcher's own code.
// A row a page says nothing of opens elsewhere, as pages/<id>.json has it. controls: { row id: one of
//   { kind: "switch", on, set(on) }
//   { kind: "choice", value, text, options: [{ id, name, detail, color, glyph }], pick(id), stay, ask(id) }
//         stay: the menu stays open, so one can be tried after another; ask: { question, detail, action, glyph } to answer
//         before that one is picked, or null
//   { kind: "slider", value (0…1), set(value), muted, toggle(), step(±1) }     step: ← → by its own steps, not 5 %
//   { kind: "info", text, danger }                      only to read; danger: the text in red
//   { kind: "list", rows: [{ id, name, glyph, detail, on, pick() }], none }     rows in the row's place; none: without any
//   { kind: "page", text, rows: as a list's, each a switch: { …, on, set(on), move(±1) } }     a page of its own; a row of
//         another kind names it: { …, kind: "info", text }
//   { kind: "view", view, at }                          a view of its own (ViewPane.qml), opened at `at` in it
//   { kind: "grid" }                                    the wallpapers' page (WallGrid.qml)
//   { kind: "action", run() }
// }, each with note (over the row's own in the JSON) and off (greyed: it does nothing just now).
Scope {
    property bool active: false             // the page shows: read what others may have changed, and go on reading
    property var controls: ({})
    function read() {}
    onActiveChanged: if (active) read()
}
