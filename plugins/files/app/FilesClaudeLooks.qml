import QtQuick
import Quickshell
import qs.kit
import "Format.js" as Format

// How a file or folder an accept made looks on its card in Claude's pane (#5471: ClaudeItemCard, the ref its path):
// its name, the folder it is in, its kind and size, a picture's thumbnail (Thumbs, the grid's cache). A path is read
// with the helper's info when its card first asks, so until then the card is its title alone (undefined), and null
// once it isn't there (moved away, trashed): struck through, "No longer here". refresh() reads them all again, as the
// pane comes back or an accept changed the disk.
Item {
    id: looks
    required property var command        // Files' helper, lib/cli.py, as the window runs it
    required property string home
    property var known: ({})              // path → info.py's answer, or null when it isn't there
    property var asked: ({})              // paths asked for, not answered yet: never twice at once

    function look(ref) {
        if (!(ref in known)) { want(ref); return undefined }
        const i = known[ref]
        if (!i) return null
        return { name: i.name, picture: thumbs.got[ref] || "", glyph: Format.glyph({ dir: i.dir, name: i.name }),
                 facts: [where(Format.parent(ref)), i.dir ? count(i.files) : i.kind, i.dir ? "" : Format.size(i.size)] }
    }
    function where(dir) { return dir === home ? "~" : dir.startsWith(home + "/") ? "~" + dir.slice(home.length) : dir }
    function count(n) { return n === undefined ? "Folder" : n === 1 ? "1 file" : n + " files" }
    function want(ref) {
        if (asked[ref]) return
        asked[ref] = true            // no change signal: it is only a guard, read by nothing on show
        Qt.callLater(() => ask(ref))
    }
    function refresh() { for (const p in known) if (!asked[p]) { asked[p] = true; ask(p) } }
    function ask(ref) {
        // --wire: a Latin-1 name keeps its byte, which Qt drops from argv (#4895)
        cli.run(["--wire", "info", Format.wire(ref)], d => {
            const k = Object.assign({}, known)
            k[ref] = d && d.path ? d : null
            known = k
            delete asked[ref]
        })
    }
    AppCli { id: cli; command: looks.command }
    Thumbs {
        id: thumbs
        helperDir: Quickshell.shellDir + "/../lib"
        rows: Object.keys(looks.known).filter(p => looks.known[p] && !looks.known[p].dir).map(p => ({ path: p, dir: false, modified: looks.known[p].modified_ms }))
        on: true
    }
}
