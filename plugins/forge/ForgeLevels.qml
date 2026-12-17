import QtQuick
import Quickshell
import qs

// Forge's part of the launcher (plugin-parts lists it while the plugin is on): the root search finds your prints by name,
// and Enter on one gives Print again and Open in Forge. Print again opens the window on its question, whether the bed is
// empty and the filament right: nothing goes to the printer from here. `nightforge list` gives them, read on every open
// of the launcher. Launcher.qml asks it like its own level files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: m
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    readonly property string cmdPath: decodeURIComponent(Qt.resolvedUrl("bin/nightforge").toString().replace(/^file:\/\//, ""))
    property var prints: []                   // list --json
    property var current: null                // the one open in Forge › NAME

    readonly property var levels: ["forgeprint"]
    readonly property var titles: ({ forgeprint: "Forge › " + (current ? current.name : "") })
    readonly property var parents: ({ forgeprint: "root" })

    function opened() { listProc.running = true }
    function entered(level) {}
    function shiftActivate(it) {}
    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        return cur.kind === "forgeagain" ? "Enter: print it again (Forge asks about the bed first)"
             : cur.kind === "forgeopen" ? "Enter: open in Forge" : ""
    }

    function choices(p) { return p.material.toUpperCase() + (p.copies > 1 ? " × " + p.copies : "") }
    function rootRows() {
        return prints.map(p => ({
            item: { kind: "forgeprint", name: p.name, glyph: "box", from: "Forge", chevron: true, id: p.id, footer: "Enter: print again, or open" },
            text: p.name, extra: p.model + " 3d print"
        }))
    }
    function items(level, q) {
        if (level !== "forgeprint" || !current) return []
        return { all: [{ kind: "forgeagain", name: "Print again", glyph: "printer", summary: choices(current) },
                       { kind: "forgeopen", name: "Open in Forge", glyph: "box" }].map(r => ({ item: r, text: r.name })) }
    }
    function activate(it) {
        if (it.kind === "forgeprint") {
            current = prints.find(p => p.id === it.id) || null
            if (current) launcher.go("forgeprint")
            return true
        }
        if (it.kind !== "forgeagain" && it.kind !== "forgeopen") return false
        launcher.open = false
        Quickshell.execDetached([cmdPath, it.kind === "forgeagain" ? "again" : "view", current.id])
        return true
    }

    Sh {
        id: listProc
        command: [m.cmdPath, "list", "--json"]
        onResult: text => { try { m.prints = JSON.parse(text) } catch (e) { m.prints = [] } }
    }
}
