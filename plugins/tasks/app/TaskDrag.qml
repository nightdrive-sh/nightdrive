import QtQuick
import qs.kit

// A task dragged out of Tasks (Jari, #3881; the kit's AppDragOut), as Mail's threads go (its OutDrag.qml, #3611):
// text/plain, a line saying what it is and how Claude reads it, for a Claude Code terminal; any app that takes text gets
// the same:
//     Task #3881: "Keyboard highlight" (Nightdrive; read it with tasks_get)
// It starts once the pointer leaves the window (TaskLine), as inside it a drag reorders a project's tasks, or moves the
// task to another project dropped on in the sidebar (over, drop: Sidebar's dropIndex shows where, as Mail's folders).
AppDragOut {
    id: root
    chip.lifted: true
    property var sidebar: null             // Sidebar: its projects take a dragged task
    property var marks: null               // Marks: a marked task dragged takes the other marked ones along (#4857)
    property var mover: null               // CutTasks: moveInto, as p's paste

    property bool held: false              // a row is dragged inside the window: the reads wait (Reads.held, #4766)
    property var target: null              // the project under it, itself: its row's place may change before the drop

    // The tasks a drag of t moves: the marked ones, in the list's order, when t is one of them; else t alone (#4857)
    function group(t) { return marks && marks.has(t) && marks.count > 1 ? marks.tasks : [t] }

    // Inside the window: the project under the pointer, if one of the dragged tasks isn't in it already
    function over(scenePos, t) {
        at = scenePos
        inside = true
        held = true
        if (!sidebar) return
        sidebar.dropIndex = sidebar.dropAt(scenePos, i => {
            const s = sidebar.sources[i]
            return s.kind === "list" && group(t).some(x => x.list_id !== s.id)
        })
        target = sidebar.sources[sidebar.dropIndex] || null
    }
    // On release: moved to the project under it, true; else false (the reorder's drop goes on)
    function drop(t) {
        const s = target
        leave()
        if (!s) return false
        mover.moveInto(group(t), null, s.id, s.name)
        return true
    }
    // The button is up (shell.qml) and the row never said so: the list scrolled it away under the drag. Else the reads
    // would wait for its drop for good
    function lost(mover) { if (held) { mover.cancel(); leave() } }
    // Out of the window, or the rows replaced under it (TaskList): it drops on nothing
    function leave() { inside = false; held = false; target = null; if (sidebar) sidebar.dropIndex = -1 }

    // The title is words that go into the user's prompt: one line, no control or direction characters, its double
    // quotes made single so the quoted title ends where it seems to, cut short (as Mail's refs.js does a subject)
    readonly property int most: 80
    function clean(s) {
        const hidden = new RegExp("[\\u0000-\\u001f\\u007f-\\u009f\\u200b-\\u200f\\u2028-\\u202e\\u2060-\\u206f\\ufeff]+", "g")
        const t = String(s || "").replace(hidden, " ").replace(/\s+/g, " ").trim().replace(/"/g, "'")
        const chars = Array.from(t)
        return chars.length > most ? chars.slice(0, most - 1).join("").replace(/\s+$/, "") + "…" : t
    }
    // Ends in a space, for the words typed after it
    function line(t) { return "Task #" + t.number + ": \"" + clean(t.title) + "\" (" + clean(t.list) + "; read it with tasks_get) " }

    function prepare(t) {
        held = true
        const ts = group(t)
        picture("list-checks", ts.length > 1 ? ts.length + " tasks" : "#" + t.number + "  " + (t.title || ""))
    }
    function start(item, t) { if (t) carry(item, { "text/plain": group(t).map(line).join("\n") }) }

    // Inside the window the chip follows the pointer, as it does once the drag is out (Jari, #3881): moved up to the
    // window's content item, so it draws over the sidebar and the list alike
    readonly property Item windowItem: Window.window ? Window.window.contentItem : null
    property point at
    property bool inside: false
    AppDragChip {
        parent: root.inside && root.windowItem ? root.windowItem : root
        visible: root.inside
        c: root.c; lifted: true
        glyph: root.chip.glyph; label: root.chip.label
        x: root.at.x + 12 - room; y: root.at.y - height / 2     // just right of the pointer, as the drag's hotSpot
        z: 1000
        opacity: 0.95
    }
}
