import QtQuick
import qs.kit

// m: the open note, or those marked, into another folder (#2016); a new folder is made as the note goes in (`notes move`
// makes it). ask(note, then): then gets the folder's path, "" for the top
AppMovePanel {
    id: root
    required property QtObject store
    property var note: null
    function ask(n, then) {
        note = n
        begin(option => then(option.path))
    }
    heading: note ? "Move " + note.title + " to" : ""
    // The top, then every folder as a tree; with text, those whose path has it, by their path
    rows: t => {
        const here = note ? note.folder || "" : ""
        const row = (path, label, depth) => ({ path: path, depth: depth, here: path === here,
                                               label: label + (path === here ? "  (here)" : ""), glyph: path ? "folder" : "notebook-pen" })
        return t ? store.folders.filter(f => f.path.toLowerCase().includes(t)).map(f => row(f.path, f.path, 0))
                 : [row("", "Notes", 0)].concat(store.folders.map(f => row(f.path, f.name, f.depth)))
    }
    taken: t => store.folders.some(f => f.path.toLowerCase() === t)
}
