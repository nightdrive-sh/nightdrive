import Quickshell

// What a page's rows are now and do. The rows themselves (name, icon, search words) are in pages/<id>.json; a page here
// says of each by its id how it stands and what changes it, through config/quickshell/prefs, the launcher's own code.
// A row a page says nothing of opens elsewhere, by its command in pages/<id>.json. controls: { row id: one of
//   { kind: "switch", on, set(on) }
//   { kind: "choice", value, text, options: [{ id, name, detail, color, icon, glyph, line }], pick(id), stay, search, ask(id) }
//         stay: the menu stays open, so one can be tried after another; ask: { question, detail, action, glyph } to answer
//         before that one is picked, or null; search: a long list, with a search line; line: a line over that option
//   { kind: "slider", value (0…1), set(value), text, muted, toggle(), step(±1) }     step: ← → by its own steps, not 5 %; text:
//         over the percentage ("Off")
//   { kind: "info", text, danger }                      only to read; danger: the text in red
//   { kind: "copy", copy, text }                        ⏎ copies `copy` (an address); "": nothing yet. title: what the toast calls it; secret: a
//         password, kept out of the clipboard's history
//   { kind: "list", rows: [{ id, name, glyph, detail, on, pick() }], none }     rows in the row's place, each a check but for
//         one that names its kind (as a page's below); none: without any
//   { kind: "page", text, rows: [{ id, name, title, glyph, icon, section, … }] }     a page of its own: each row a switch
//         { …, on, set(on), move(±1) }, but for one that names its kind, any here but "list" and "grid"; a "page" opens
//         further, and closes by itself once its row is gone. section: a heading over the rows that share it
//         filter: a long page (every app): the search line's words while it is open, and what is typed finds its rows by
//         their name and words; deep, on a row: only a search shows it
//   { kind: "text", value, save(text), title, hint, action, check(text), text, secret }     typed in a panel (TextPanel.qml): ⏎
//         saves, Esc doesn't. title: the panel's, else the row's name; action: its button's word; check: why it can't be that,
//         or ""; secret: a password, neither shown nor filled in; without value it is an add row (glyph "plus")
//   { kind: "item", text }                              there to be removed: ⏎ asks as d does (remove, below)
//   { kind: "view", view, at }                          a view of its own (ViewPane.qml), opened at `at` in it
//   { kind: "grid" }                                    the wallpapers' page (WallGrid.qml)
//   { kind: "action", run(), ask, opens }              opens: ↗, it opens outside the window
//   { kind: "terminal", run: [command, …], ask }        runs it in a terminal, and the row says so
//         ask, on both: { question, detail, action, glyph } to answer first
// }, each with note, name and glyph (over the row's own in the JSON), wraps (a long note whole, on more lines) and off (greyed: it does nothing just now), any with mark: a
// glyph at its end in its kind's place (a lock), and any with remove: { question, detail, action, glyph, run() }, a bin at
// its end that asks first, as d does.
// away: true on a row of the JSON that means nothing just now (the daily backup, before one is set up): it isn't there.
// Rows may come, go and change places as they are read: the pick stays on its row by its id, so an id is what the row is
// (a network's name), never its place. comes: true on one that comes and goes by itself (a network, a device): as it goes
// nothing is picked, rather than the next one.
Scope {
    property bool active: false             // the page shows: read what others may have changed, and go on reading
    property string inside: ""              // the row whose own page is open: what only that shows is read only then
    property var controls: ({})
    signal said(string text, bool danger)   // told in passing (a toast): what failed on a row that may be gone
    function read() {}
    onActiveChanged: if (active) read()
}
