//@ pragma EnableQtWebEngineQuick
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Maps (#5929): a map of the world from OpenStreetMap's data, in the desk's colours. The map is MapView (its drawing
// WebMap and web/), over it the search (SearchBox) and the picked place (PlaceCard, from Lookup), the sidebar MapsSidebar;
// this file holds the window together: its keys (kit/AppKeys, their sheet KeyHelp), its place and the IPC. The pragma above is Nightdrive's Quickshell's (0.3.2-4 on): it makes a WebEngineView
// possible, and an older one only warns about it.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Maps"
        implicitWidth: 1200
        implicitHeight: 780
        color: c.bg
        onClosed: { place.close(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        // The map's own light or dark, once chosen (t); until then the desk's: light on a light background
        property string shade: ""
        readonly property bool light: shade ? shade === "light" : c.solid.hslLightness > 0.5
        function turnLight() { shade = light ? "dark" : "light" }

        function copy(text, what) { clip.copy(text); toast.show(what + " copied") }
        // Recents taken out, and back with ⌘Z or the toast's Undo
        function forget(rows, words) {
            const before = lookup.recents
            lookup.write(before.filter((r, i) => !rows.includes(i)))
            toast.show(words, { action: "Undo", run: () => {
                const since = lookup.recents.filter(r => !before.some(b => lookup.same(r, b)))     // looked up meanwhile
                lookup.write(since.concat(before).slice(0, lookup.keep))
            } })
        }
        // `maps open geo:…` and a geo: link clicked in another app
        function link(uri) {
            linker.ask(lookup.args("link", "--", uri), (to, error) => {
                if (!to) toast.show(error || "That link has no place in it.", { danger: true })
                else if (to.find) search.find(to.find, to.lat === null ? null : to)
                else { lookup.here(Object.assign({ exact: true }, to)); map.toPlace(lookup.place) }
            })
        }
        Lookup { id: lookup; onShown: p => map.toPlace(p) }
        Ask { id: linker; command: lookup.command }
        ClipCopy { id: clip }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "maps"
                c: win.look
                sheet: sheet; sidebar: nav; list: map; view: null; search: search.field
                marks: false
                navCount: lookup.recents.length; navIndex: lookup.index
                onNavPicked: i => lookup.pick(lookup.recents[i], true)
                does: ({
                    move: d => map.pan(0, d),
                    close: () => { if (!lookup.place) return keys.pass; lookup.close() },
                    copy: () => { if (lookup.place) win.copy(card.fullAddress, "Address") },
                    undo: () => toast.act(),
                    reload: () => { map.reload(); lookup.read() },
                    quit: () => { place.close(); Qt.quit() }
                })
                navDoes: ({ "delete": i => { if (lookup.recents[i]) win.forget([i], "Removed from Recents") } })
                own: ({
                    w: () => card.openWebsite(),
                    "←": () => map.pan(-1, 0), "→": () => map.pan(1, 0),
                    "+": () => map.zoomBy(1), "=": () => map.zoomBy(1), "-": () => map.zoomBy(-1),
                    "⌘+": () => map.zoomBy(1), "⌘=": () => map.zoomBy(1), "⌘-": () => map.zoomBy(-1),
                    "0": () => map.toOpened(), "⌘0": () => map.toOpened(),
                    t: () => win.turnLight()
                })
                ownRepeats: ["+", "=", "-", "⌘+", "⌘=", "⌘-"]
            }

            MapsSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : 240
                Layout.fillWidth: keys.onePane
                z: 1
                c: win.look
                lookup: lookup
                onPicked: i => { lookup.pick(lookup.recents[i], true); if (keys.onePane) keys.toList() }
                onRemoved: i => win.forget([i], "Removed from Recents")
                onCleared: win.forget(lookup.recents.map((r, i) => i), "Recents cleared")
            }
            MapView {
                id: map
                visible: keys.listShown
                focus: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                light: win.light
                // The card at the left, or in a narrow window at the foot, over the map's credit
                readonly property bool slim: width < 640
                pin: lookup.place
                coverLeft: lookup.place && !slim ? card.x + card.width : 0
                coverFoot: lookup.place && slim ? height * 0.45 + 46 : 0
                onLightAsked: win.turnLight()
                onAsked: at => { map.clear(at); lookup.here(at) }
                AppFloatCard {
                    id: opener
                    c: win.look
                    visible: !keys.navShown
                    x: 16; y: 16; width: 36; height: 36
                    AppIconButton {
                        anchors.centerIn: parent
                        c: win.look; width: 28; height: 28; glyphSize: 16; hitSize: 34
                        glyph: "panel-left"; tip: "Search and places"; keys: "Tab"
                        onClicked: keys.toSidebar()
                    }
                }
                PlaceCard {
                    id: card
                    c: win.look
                    lookup: lookup
                    visible: !!lookup.place && !search.open
                    brief: map.slim
                    x: map.slim ? 12 : 16
                    y: map.slim ? map.height - 46 - height : 70
                    width: map.slim ? map.width - 24 : 340
                    room: map.slim ? map.height * 0.45 : map.height - 122
                    onCopied: (text, what) => win.copy(text, what)
                }
                SearchBox {
                    id: search
                    c: win.look
                    lookup: lookup
                    view: map.view
                    x: opener.visible ? 60 : 16; y: 16
                    width: Math.min(opener.visible ? 340 - 44 : 340, map.width - x - 64)
                    room: map.height - y - 52
                    onPicked: place => { keys.toList(); lookup.pick(place) }
                }
            }
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // Where the map was is what stays after the user's own close too: a map opens where one left it, without the card
    AppPlace {
        id: place
        name: "maps"
        readonly property var closed: ({ view: map.view, shade: win.shade })
        state: Object.assign({ place: lookup.place ? Object.assign({}, lookup.place, { details: undefined }) : null }, closed)
        rest: closed
        onLoaded: kept => {
            if (kept) {
                win.shade = ["light", "dark"].includes(kept.shade) ? kept.shade : ""
            }
            map.place(kept ? kept.view : null)
            if (kept && kept.place) { lookup.set(kept.place); lookup.read() }
        }
    }
    IpcHandler {
        target: "maps"
        // `maps at LAT,LNG[,ZOOM]`, and the tests: where to
        function go(lat: real, lng: real, zoom: real): bool { return map.goTo({ lat: lat, lng: lng, zoom: zoom }, 1600) }
        // `maps open WORDS`: the first place they find; `maps geo:…`
        function find(text: string): void { keys.toList(); search.find(text) }
        function link(uri: string): void { keys.toList(); win.link(uri) }
        // Where it is and what it shows, as JSON
        function where(): string {
            return JSON.stringify(Object.assign({ drawn: map.drawn, light: win.light, place: lookup.place, busy: lookup.busy,
                                                  found: search.open ? search.found.map(p => p.name) : [], index: search.index }, map.view))
        }
    }
    // `maps restart` (kit/app.sh) asks this first
    IpcHandler { target: "leave"; function quit(): void { place.leave(); Qt.quit() } }
    AppReload {}
}
