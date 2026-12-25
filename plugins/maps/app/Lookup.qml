import QtQuick
import Quickshell
import Quickshell.Io

// The picked place and those looked up last. The services are asked by lib/cli.py; a place is what it gives: { id, name,
// kind, glyph, lat, lng, address, brief, cc, zoom, box } and, once looked up, { details }.
Item {
    id: root
    readonly property var command: ["python3", Quickshell.shellDir + "/../lib/cli.py"]
    readonly property string lang: Qt.locale().name.split("_")[0].replace(/^C$/, "")
    readonly property int keep: 20

    property var place: null            // the picked one, whose card shows
    property real readAt: 0             // when its details came: open now is told for that moment
    readonly property bool busy: asker.busy
    property string trouble: ""         // its details can't be read
    property var recents: []

    signal shown(var place)             // picked, and to be gone to

    function args(what, ...more) { return [what, "--json", "--lang=" + lang].concat(more) }

    // A place found, or picked again from the list. Its order there stays then, so the keys go on down it
    function pick(p, fromList) {
        set(p)
        if (!fromList) remember(p)
        shown(p)
        read()
    }
    function set(p) { asker.drop(); trouble = ""; place = today(p) }
    // A kind kept on the disk in words Maps no longer uses, in today's (lib/osmplace.py's OLD_KINDS)
    readonly property var oldKinds: ({ "Place": "", "Place on the map": "Dropped pin", "Sight": "Attraction" })
    function today(p) { return p && p.kind in oldKinds ? Object.assign({}, p, { kind: oldKinds[p.kind] }) : p }
    function close() { set(null) }

    // Its details, by its id; quietly again when the place's hours have turned
    function read() {
        if (!place || !place.id) return
        const id = place.id
        asker.ask(args("place", "--", id), (found, error) => {
            trouble = error || (found ? "" : "This place is no longer in OpenStreetMap.")
            if (!found) return
            // Where the search or the click had it, and its name: a station's middle isn't where its mark is
            place = Object.assign({}, named(found, place.name), { lat: place.lat, lng: place.lng, zoom: place.zoom, box: place.box })
            readAt = Date.now()
        })
    }
    // A found place under the name it was asked by. One named by its address then shows the whole address under the new name
    function named(found, name) {
        return !name || name === found.name ? found : Object.assign({}, found, { name: name, address: found.full || found.address })
    }
    // What is at a point of the map: `at` is { lng, lat, zoom }, and { id, name } of a mark clicked, or a link's { name }.
    // quiet: a row of the sidebar's with its own kind, which Recents needn't have
    function here(at) {
        const spot = at.lat.toFixed(5) + ", " + at.lng.toFixed(5)
        set({ id: at.id || "", name: at.name || spot, kind: "", glyph: "map-pin", lat: at.lat, lng: at.lng, address: [], brief: "",
              cc: "", zoom: at.zoom || 16, box: null })
        const near = at.exact ? 18 : at.zoom || 18       // a link means the very point, however wide it wants the map
        asker.ask(at.id ? args("place", "--", at.id) : args("here", "--zoom=" + near, "--", at.lat + "," + at.lng), (found, error) => {
            // A mark whose place is gone since, or that Nominatim leaves out: the address there, under the mark's name
            if (!found && !error && at.id) { here(Object.assign({}, at, { id: "", exact: true })); return }
            trouble = error
            if (!found) return
            place = Object.assign({}, named(found, at.name), { lat: at.lat, lng: at.lng, zoom: at.zoom || found.zoom, box: null })
            // A name of the link's own: the shop found at the point isn't it, so only the address is taken from there
            if (at.name && !at.id) place = Object.assign({}, place, { id: "", kind: at.quiet ? at.kind || "" : "Dropped pin", glyph: "map-pin", details: null })
            readAt = Date.now()
            if (!at.quiet) remember(place)
        })
    }

    // Recents --------------------------------------------------------------------------------------------------------
    // To a metre where neither has an id, as the favourites' files are named (lib/favstore.py)
    function same(a, b) { return a.id || b.id ? a.id === b.id : a.lat.toFixed(5) === b.lat.toFixed(5) && a.lng.toFixed(5) === b.lng.toFixed(5) }
    function remember(p) {
        const kept = Object.assign({}, p)
        delete kept.details             // read anew each time: hours change
        write([kept].concat(recents.filter(r => !same(r, p))).slice(0, keep))
    }
    function write(list) { recents = list; file.setText(JSON.stringify(list)) }

    FileView {
        id: file
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/maps/recents.json"
        blockLoading: true
        printErrors: false              // none on a first start
        onLoaded: {
            try {
                const list = JSON.parse(text())
                root.recents = list.filter(r => r && typeof r.name === "string" && typeof r.lat === "number" && typeof r.lng === "number").map(root.today)
            } catch (e) { console.warn("Maps: recents.json can't be read: " + e) }
        }
    }

    // Its hours turn, or a new day begins, while the card is open: read again (from the disk, mostly). By the clock, as a
    // long timer stands still while the computer sleeps
    Timer {
        interval: 30000; repeat: true
        running: !!root.place && !!root.place.id && !!root.place.details && !!root.place.details.hours && !!root.place.details.hours.now
        onTriggered: {
            const turn = root.place.details.hours.now.changes, now = Date.now()
            if (!asker.busy && (turn && now >= root.readAt + turn * 1000 || new Date(now).toDateString() !== new Date(root.readAt).toDateString())) root.read()
        }
    }
    Ask { id: asker; command: root.command }
}
