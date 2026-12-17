import QtQuick
import Quickshell
import Quickshell.Io

// The Home app's rooms for the launcher's Home (#5092): while the app (plugins/home) is installed and has its rooms
// saved, the launcher shows those, in the app's order, instead of Home Assistant's areas. Read from the shared settings'
// home.json `rooms` (plugins/home/lib/layout.py, sections.py and blocks.py say what is in it), never written here.
// A room's devices are what its page shows: its sections' blocks in order, or its lights while it has no sections.
// Only those Home Assistant's states have (Home.states: what the launcher can switch) are listed; a sensor stays the app's.
Item {
    id: a
    readonly property bool installed: Plugins.has("home")
    // null while the launcher keeps Home Assistant's areas: no app, or one that hasn't saved its rooms yet (it then
    // only suggests them, from the same areas)
    readonly property var saved: installed && Array.isArray(settings.values.rooms) ? settings.values.rooms : null
    readonly property bool on: saved !== null
    // [{ id, name, glyph, tint, group, sections: [{ title, ents: [state with the app's name, area: the room's name] }] }]
    readonly property var rooms: on ? build(saved, Home.states) : []

    NdSettings { id: settings; area: "home" }

    // A room's icon has the colour it has in the app's sidebar (#5127): home.json keeps its name, the kit's palette the
    // colour. undefined: none, or a name this palette doesn't have
    FileView {
        id: paletteFile
        path: decodeURIComponent(String(Qt.resolvedUrl("kit/palette.json")).replace(/^file:\/\//, ""))
        blockLoading: true
        printErrors: false
    }
    readonly property var palette: { try { return JSON.parse(paletteFile.text()) } catch (e) { return [] } }
    function tintOf(name) { const p = palette.find(p => p.name === name); return p ? p.color : undefined }

    // blocks.py's TYPES: the domains each block type takes. A block of another type, or with an entity its type doesn't
    // take, shows as "Needs a newer Home" in the window, so it isn't listed here either
    readonly property var takes: ({ light: ["light"], lights: ["light"], switch: ["switch", "input_boolean", "fan"],
        button: ["scene", "script", "button", "input_button"], slider: ["number", "input_number"], climate: ["climate"],
        sensor: ["sensor", "binary_sensor"], cover: ["cover"], lock: ["lock"] })
    // The entities a block shows, as blocks.py's entities(): a group of lights without a list of its own is the page's
    // lights. The window switches such a group as one; the launcher lists its lights one by one
    function blockIds(b, own) {
        if (!b || typeof b !== "object" || !takes.hasOwnProperty(b.type)) return []
        const fits = id => typeof id === "string" && takes[b.type].indexOf(id.split(".")[0]) >= 0
        if (b.type === "lights") {
            if (b.entity !== undefined) return []
            const ids = Array.isArray(b.entities) && b.entities.length ? b.entities : own
            return ids.every(fits) ? ids : []
        }
        return fits(b.entity) ? [b.entity] : []
    }
    // Home Assistant's name with the room's name taken off its start, as the app shows a light without a name of its own
    function plainName(name, room) {
        const n = String(name || ""), r = String(room || "")
        return r && n.toLowerCase().indexOf(r.toLowerCase() + " ") === 0 ? n.slice(r.length + 1) : n
    }
    function build(list, states) {
        const byId = {}
        for (const e of states) byId[e.id] = e
        const out = []
        for (const r of list) {
            if (!r || typeof r.id !== "string") continue
            const name = typeof r.name === "string" && r.name.trim() ? r.name.trim() : "Group"
            const lights = Array.isArray(r.lights) ? r.lights.filter(li => li && typeof li.id === "string") : []
            const own = lights.map(li => li.id)
            const given = {}                 // the user's own names: a light's in the room, a single block's
            for (const li of lights) if (typeof li.name === "string" && li.name.trim()) given[li.id] = li.name.trim()
            const secs = Array.isArray(r.sections)
                ? r.sections.filter(s => s && typeof s === "object").map(s => ({ title: typeof s.title === "string" ? s.title.trim() : "",
                      blocks: Array.isArray(s.blocks) ? s.blocks : [] }))
                : [{ title: "", blocks: lights.map(li => ({ type: "light", entity: li.id })) }]
            const seen = {}
            const sections = []
            for (const s of secs) {
                const ents = []
                for (const b of s.blocks) {
                    const ids = blockIds(b, own)
                    for (const id of ids) {
                        const e = byId[id]
                        if (!e || seen[id]) continue
                        seen[id] = true
                        const mine = ids.length === 1 && typeof b.name === "string" && b.name.trim() ? b.name.trim() : given[id]
                        ents.push(Object.assign({}, e, { name: mine || plainName(e.name, name), area: name }))
                    }
                }
                sections.push({ title: s.title, ents: ents })
            }
            out.push({ id: r.id, name: name, glyph: typeof r.glyph === "string" && r.glyph ? r.glyph : "house", tint: tintOf(r.colour),
                       group: typeof r.group === "string" ? r.group.trim() : "", sections: sections })
        }
        return out
    }
    function room(id) { return rooms.find(r => r.id === id) || null }
    function ents(r) { return r ? r.sections.reduce((all, s) => all.concat(s.ents), []) : [] }
    // Every device once, for a search over all the rooms (a light on two pages would show twice)
    function allEnts() {
        const seen = {}
        return rooms.reduce((all, r) => all.concat(ents(r)), []).filter(e => seen[e.id] ? false : (seen[e.id] = true))
    }
    // The app's window, started or brought forward (its own command does both, as Hyper H)
    readonly property var openCmd: [Quickshell.env("HOME") + "/.local/bin/nighthome"]
}
