//@ pragma EnableQtWebEngineQuick
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Maps (#5929): a map of the world from OpenStreetMap's data, in the desk's colours. The map is MapView (its drawing
// WebMap and web/), over it the search (SearchBox) and the picked place (PlaceCard, from Lookup), the sidebar MapsSidebar
// (Favourites, saved with FavouritePanel, and Recents);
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
        onClosed: win.quit()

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

        // Favourites -------------------------------------------------------------------------------------------------
        readonly property var favourite: favourites.of(lookup.place)
        // Recents without those that are favourites, which have their row over them; at: the place in lookup's
        readonly property var recents: lookup.recents.map((r, i) => ({ place: r, at: i })).filter(r => !favourites.of(r.place))
        readonly property int navIndex: {
            if (favourite) return favourites.list.indexOf(favourite)
            const i = lookup.place ? recents.findIndex(r => lookup.same(r.place, lookup.place)) : -1
            return i < 0 ? -1 : favourites.list.length + i
        }
        function goNav(i) {
            const saved = favourites.list.length
            if (i < saved) goFavourite(favourites.list[i])
            else if (recents[i - saved]) lookup.pick(recents[i - saved].place, true)
        }
        // clicked: its mark on the map, which stays where it is
        function goFavourite(f, clicked) {
            favourites.last = f.key
            const p = favourites.bare(f)
            if (!p.id && !(p.address || []).length) lookup.here({ lat: p.lat, lng: p.lng, zoom: p.zoom, name: p.name, exact: true, quiet: true })
            else { lookup.set(p); lookup.read() }
            if (clicked) map.clear(p); else map.toPlace(lookup.place)
        }
        // Save, or a saved one's name, icon and note
        function keepPlace() {
            if (!lookup.place) return keys.pass
            if (favourite && favourite.saved) { panel.begin(favourite); return }
            if (lookup.busy && !lookup.place.kind) { toast.show("Still looking it up: a moment"); return }
            panel.begin(lookup.place)
        }
        property var saving: null           // what the panel gave, until it is on the disk
        function save(given, target, said) {
            saving = { target: target, said: said }
            favourites.save(given, d => {
                saving = null
                if (given.key) { toast.show("Saved"); return }
                toast.show(d.saved.name + " is in Favourites", { action: "Undo", run: () => favourites.remove(d.saved) })
            }, () => { saving = null; if (!panel.visible) panel.begin(target, said) })
        }
        function unsave(f) {
            if (!f.saved) { toast.show(f.name + " is one of your Places: they are in Settings › Network"); return }
            favourites.remove(f, d => {
                if (d.removed) toast.show(f.name + " removed from Favourites", { action: "Undo", run: () => favourites.save(d.removed) })
            })
        }
        function makePlace(f) {
            favourites.makePlace(f, d => toast.show(d.name + " is a Place now: Remind and Schedule know it",
                                                    { action: "Undo", run: () => favourites.unmakePlace(d.name, d.previous) }))
        }
        // A row of the sidebar's: a favourite has a key
        function drop(p) {
            if (p.key) { unsave(p); return }
            const at = lookup.recents.findIndex(r => lookup.same(r, p))
            if (at >= 0) forget([at], "Removed from Recents")
        }
        function dropRow(i) {
            const saved = favourites.list.length, row = i < saved ? favourites.list[i] : (recents[i - saved] || {}).place
            if (row) drop(row)
        }
        // On its way out, what is written in the panel first on the disk
        function quit() { place.close(); draft.quit() }

        // `maps open geo:…` and a geo: link clicked in another app
        function link(uri) {
            linker.ask(lookup.args("link", "--", uri), (to, error) => {
                if (!to) toast.show(error || "That link has no place in it.", { danger: true })
                else if (to.find) search.find(to.find, to.lat === null ? null : to)
                else { lookup.here(Object.assign({ exact: true }, to)); map.toPlace(lookup.place) }
            })
        }
        Lookup { id: lookup; onShown: p => map.toPlace(p) }
        Favourites { id: favourites; lookup: lookup; onFailed: why => toast.show(why, { danger: true }) }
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
                navCount: favourites.list.length + win.recents.length; navIndex: win.navIndex
                onNavPicked: i => win.goNav(i)
                does: ({
                    move: d => map.pan(0, d),
                    close: () => { if (!lookup.place) return keys.pass; lookup.close() },
                    copy: () => { if (lookup.place) win.copy(card.fullAddress, "Address") },
                    rename: () => win.keepPlace(),          // one not saved yet gets its name as it is
                    "delete": () => win.favourite && win.favourite.saved ? win.unsave(win.favourite) : keys.pass,
                    undo: () => toast.act(),
                    reload: () => { map.reload(); lookup.read() },
                    quit: () => win.quit()
                })
                navDoes: ({ "delete": i => win.dropRow(i), rename: () => win.keepPlace() })
                own: ({
                    f: () => win.keepPlace(),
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
                favourites: favourites; recents: win.recents; index: win.navIndex
                onPicked: i => { win.goNav(i); if (keys.onePane) keys.toList() }
                onRemoved: p => win.drop(p)
                onEdited: f => panel.begin(f)
                onPlaceAsked: f => win.makePlace(f)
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
                marks: favourites.list.filter(f => f !== win.favourite)
                    .map(f => ({ key: f.key, name: f.name, glyph: Icons.g(f.glyph || "map-pin"), lng: f.lng, lat: f.lat }))
                coverLeft: lookup.place && !slim ? card.x + card.width : 0
                coverFoot: lookup.place && slim ? height * 0.45 + 46 : 0
                onLightAsked: win.turnLight()
                onMarkAsked: key => { const f = favourites.list.find(f => f.key === key); if (f) win.goFavourite(f, true) }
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
                    lookup: lookup; favourite: win.favourite
                    onSaveAsked: win.keepPlace()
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
                    lookup: lookup; favourites: favourites
                    view: map.view
                    x: opener.visible ? 60 : 16; y: 16
                    width: Math.min(opener.visible ? 340 - 44 : 340, map.width - x - 64)
                    room: map.height - y - 52
                    onPicked: place => { keys.toList(); if (place.key) win.goFavourite(place); else lookup.pick(place) }
                }
            }
        }
        FavouritePanel {
            id: panel
            c: win.look
            behind: content
            onSaved: (given, target, said) => win.save(given, target, said)
            onClosed: if (keys.navShown && !keys.listShown) nav.forceActiveFocus(); else map.forceActiveFocus()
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
    // A name or a note being written, back after a crash or a restart
    AppDraft {
        id: draft
        name: "maps"
        value: panel.unsaved || win.saving
        ready: !panel.visible && !win.saving
        put: kept => { panel.begin(kept.target, kept.said); return true }
        leave: () => { place.leave(); draft.quit() }
        onFailed: why => toast.show(why, { danger: true })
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
                                                  favourite: win.favourite ? win.favourite.name : "", favourites: favourites.list.map(f => f.name),
                                                  found: search.open ? search.found.map(p => p.name) : [], index: search.index }, map.view))
        }
    }
    AppReload {}
}
