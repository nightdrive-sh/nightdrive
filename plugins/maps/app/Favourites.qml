import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// The places you saved and your Places with a centre, from lib/favourites.py (its fields there), kept as the disk has them:
// also what the Hub's sync brings. `list` is by name.
Item {
    id: root
    required property QtObject lookup
    property var list: []
    property bool loaded: false
    property string last: ""            // the key of the one picked last: two may be at one point

    signal failed(string why)

    // The one a place on the card is, or null: the one picked, else a saved one before a Place
    function of(p) {
        if (!p) return null
        const here = list.filter(f => lookup.same(f, p))
        return here.find(f => f.key === last) || here.find(f => f.saved) || here[0] || null
    }
    // A favourite as a place for the card, without what is only a favourite's
    function bare(f) {
        const p = Object.assign({}, f)
        for (const k of ["key", "saved", "place", "note", "radius", "created", "updated"]) delete p[k]
        return p
    }
    function take(all) { list = all; loaded = true }
    function run(args, then, input, failing) {
        cli.run(args, (d, error) => {
            if (!d) { failed(error || "That didn't work."); if (failing) failing(); return }
            take(d.all)
            if (then) then(d)
        }, input === undefined ? undefined : JSON.stringify(input))
    }
    // A place of Lookup's under a name, icon and note; or { key, … } of one saved, with what changes
    function save(place, then, failing) { run(["save"], then, place, failing) }
    function remove(f, then) { run(["remove", f.key], then) }
    function makePlace(f, then) { run(["place", f.key], then) }
    function unmakePlace(name, previous) { run(["unplace", name, previous]) }

    // Those a search's words are in the name of; exact: whose name they are
    function named(words, exact) {
        const w = words.toLowerCase()
        return list.filter(f => exact ? f.name.toLowerCase() === w : f.name.toLowerCase().includes(w))
    }

    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/favourites.py"]
    AppCli { id: cli; command: root.command }
    Process {
        id: watch
        running: true
        command: root.command.concat(["watch"])
        stdout: SplitParser { onRead: line => { try { root.take(JSON.parse(line)) } catch (e) { console.warn("Maps: favourites: " + e) } } }
        onExited: again.restart()
    }
    Timer { id: again; interval: 5000; onTriggered: watch.running = true }
}
