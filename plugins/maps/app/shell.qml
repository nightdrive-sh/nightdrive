//@ pragma EnableQtWebEngineQuick
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Stops.js" as Stops

// Maps (#5929): a map of the world from OpenStreetMap's data, in the desk's colours. The map is MapView (its drawing
// WebMap and web/), over it the search (SearchBox) and the picked place (PlaceCard, from Lookup), the sidebar MapsSidebar
// (its rows SideRows, each list a FoldList: Favourites, kept by Favourites and saved with FavouritePanel, first of them Home and Work, asked for with HomeWorkCard; and Recents; their right click's menu PlaceMenu; a route's places, ways and steps, from Route, the way picked of them kept by RoutePick, changed by RouteHands, listed by RouteRows, what is under the ways by RouteFolds);
// the electric car CarPanel, what is left in it on a route Charge.js, where to charge ChargePlan (shown by ChargeProposal, its stops taken by ChargeStops, one opened on the map ChargeTile); a stop suggested SuggestStops, made by RouteHands;
// the routes saved SavedRoutes (the open one of them RouteKeep, named in RouteNamePanel, what has changed on it RouteNews); where this computer is Here (asked for by HereAsk, its words HereCard); ⌘K's menu PlaceJump; services of a kind in view Services (their list ServiceList, over the map ServiceBar);
// the charging points Chargers (their choices ChargerFilter, their words ChargerNote); the traffic's disturbances Traffic (one opened TrafficTile, a route's RouteTraffic); this file holds the window together: its keys (kit/AppKeys, their sheet KeyHelp), its place and the IPC. The pragma above is Nightdrive's Quickshell's (0.3.2-4 on): it makes a WebEngineView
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
        property bool keysSeen: false       // the key sheet's rows are made the first time it shows
        readonly property QtObject look: c
        // For the parts made later: in one of those `lookup: lookup` would be its own property, not the id here
        readonly property var its: ({ lookup: lookup, favourites: favourites, chargers: chargers, here: here, content: content })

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
        readonly property var favourite: rows.favourite
        readonly property SideRows rows: SideRows { favourites: favourites; lookup: lookup; route: route; trips: trips; blank: win.blank }
        readonly property Item finder: address.visible ? address.finder : search      // the search in use
        property string blank: ""           // "home" or "work" without an address, whose row the keys are on: ⏎ asks for it
        Connections { target: lookup; function onPlaceChanged() { if (lookup.place) win.blank = win.rows.trip = "" } }
        property int pointed: -1            // while a route's end is picked: the row the keys are on, given by ⏎
        readonly property int navCount: services.on ? services.list.length : nav.steps ? stops.rows.count : rows.count
        readonly property int navIndex: {
            if (route.picking) return pointed
            if (services.on) return services.index
            if (route.open) return stops.rows.index
            return rows.index
        }
        function goNav(i) {
            const row = rows.at(i), p = row && row.place
            if (route.picking) { if (p) stops.give(p); else if (row) pointed = rows.turn(row.list); return }
            if (services.on) { goService(services.list[i]); return }
            if (route.open) { stops.rows.go(i); return }
            rows.stood = row && !p ? row.list.name : ""
            blank = p && p.empty ? p.which : ""
            rows.trip = p && p.places ? p.key : ""
            if (blank || rows.trip) lookup.close()
            else if (p && row.list === rows.saved) goFavourite(p)
            else if (p) lookup.pick(p, true)
        }
        function enterMore() {
            const row = rows.at(rows.index), i = rows.turn(row.list)
            if (row.list.open) goNav(i)
        }
        // Home and Work ----------------------------------------------------------------------------------------------
        function askAddress(which) {
            blank = ""
            lookup.close()
            services.close()
            if (route.open) route.close()
            if (search.field.text) search.field.text = ""
            keys.toList()
            address.begin(which)
        }
        function addressOf(which) { return which === "work" ? "Work address" : "Home address" }
        function giveAddress(which, p, move) {
            favourites.giveAddress(which, p, move, d => {
                const f = favourites.usual(which)
                if (f) map.goTo({ lat: f.lat, lng: f.lng, zoom: 14 }, 1600)
                toast.show(addressOf(which) + (d.undo.was ? " changed" : " saved"), { action: "Undo", run: () => favourites.back(d.undo) })
            })
        }
        function takeAddress(which) {
            favourites.takeAddress(which, d => toast.show(addressOf(which) + " removed", { action: "Undo", run: () => favourites.back(d.undo) }))
        }
        // Services ----------------------------------------------------------------------------------------------------
        function startServices(kind) {
            search.field.text = ""
            lookup.close()
            keys.toList()
            // Charging points are a layer of their own, with what is free now
            if (kind.tags.length) services.begin(kind.id); else { services.close(); chargers.everywhere = true }
        }
        function searchArea() {
            if (!services.moved) return keys.pass
            const at = services.tooWide ? services.near() : null
            if (at) map.goTo(at, 600)
            services.search(at)
        }
        function goService(p, clicked) {
            if (!p) return
            const q = services.bare(p)
            lookup.set(q)
            if (clicked) lookup.remember(q)     // not each one the keys go past: Recents has room for 20
            lookup.read()
            if (clicked) map.clear(q); else map.toSee(q)
        }
        Services { id: services; lookup: lookup; view: map.view; wide: map.width; high: map.height; here: here.spot; secret: map.went !== null; watched: content.Window.active }
        KindUse { id: kindUse }
        // Charging points --------------------------------------------------------------------------------------------
        function isPlace(p) { return !!lookup.place && lookup.same(p, lookup.place) }
        // Where this computer is --------------------------------------------------------------------------------------
        // The Place it is at, as the map's mark of it (a favourite, if it is one too)
        readonly property var herePlace: here.spot && here.spot.place ? favourites.list.find(f => f.place === here.spot.place) || null : null
        // Add stop › A place…: one asked for, not the one on the card
        function askStop() { lookup.close(); stops.closeTile(); stops.add() }
        function goHere() { search.field.text = ""; lookup.close(); keys.toList(); here.find() }
        // Another place looked at, or the route's place given otherwise, before the answer: it isn't wanted any more
        Connections { target: lookup; function onPlaceChanged() { if (lookup.place && here.busy) here.clear() } }
        Connections { target: route; function onPickingChanged() { if (here.then) here.clear() } }
        Here { id: here; lookup: lookup; onFound: spot => map.toHere(spot); onServiceChanged: if (service) hereAsk.made() }
        Chargers { id: chargers; lookup: lookup; route: route; map: map; watched: content.Window.active; listing: stops.rows.charging }
        // Route ------------------------------------------------------------------------------------------------------
        RouteHands {
            id: stops
            win: win; route: route; lookup: lookup; services: services; chargers: chargers; charge: charge; here: here; traffic: traffic
            map: map; toast: toast; keys: keys; search: search
        }
        Traffic { id: traffic; hands: stops; watched: content.Window.active }
        ChargeStops { id: charge; look: c; route: route; lookup: lookup; chargers: chargers; hands: stops; map: map; toast: toast; hidden: search.open }
        // A place is asked for: the sidebar and the map's clicks are for it
        Connections { target: route; function onPickingChanged() { if (route.picking) services.close() } }
        // clicked: its mark on the map, which stays where it is
        function goFavourite(f, clicked) {
            favourites.last = f.key
            const p = favourites.bare(f)
            if (chargers.isOne(p)) lookup.set(p)
            else if (!p.id && !(p.address || []).length) lookup.here({ lat: p.lat, lng: p.lng, zoom: p.zoom, name: p.name, kind: p.kind, exact: true, quiet: true })
            else { lookup.set(p); lookup.read() }
            if (clicked) map.clear(p); else map.toPlace(lookup.place)
        }
        // The saved route the keys are on in the sidebar, or null
        readonly property var onTrip: !route.open && !lookup.place && rows.trip ? trips.list.find(d => d.key === rows.trip) || null : null
        function openTrip(d) { rows.trip = blank = ""; keep.open(d) }
        // Save, or a saved one's name, icon and note; with no place on the card, the open route or the saved one the keys are on
        function keepPlace() {
            if (onTrip) { keep.ask(onTrip); return }
            if (!lookup.place && route.open && !route.picking && !services.on) { keep.ask(null); return }
            if (!lookup.place && blank && !route.open) { askAddress(blank); return }
            if (!lookup.place) return keys.pass
            if (favourite && !favourite.saved && favourite.which) { askAddress(favourite.which); return }
            if (favourite && favourite.saved) { panel.made().begin(favourite); return }
            if (lookup.busy && !lookup.place.kind) { toast.show("Still loading, try again in a moment"); return }
            if (chargers.unread) { toast.show(chargers.cardTrouble ? "Can't be saved: its details didn't load" : "Still loading, try again in a moment"); return }
            panel.made().begin(lookup.place)
        }
        readonly property bool editing: panel.item !== null && panel.item.visible
        property var saving: null           // what the panel gave, until it is on the disk
        function save(given, target, said) {
            saving = { target: target, said: said }
            favourites.save(given, d => {
                saving = null
                if (given.key) { toast.show("Saved"); return }
                toast.show(d.saved.name + " saved to Favourites", { action: "Undo", run: () => favourites.remove(d.saved) })
            }, () => { saving = null; if (!win.editing) panel.made().begin(target, said) })
        }
        // words: what was being written of it in the panel, which Undo opens again with them
        function unsave(f, words) {
            if (!f.saved && f.which) { takeAddress(f.which); return }
            if (!f.saved) { toast.show(f.name + " can be removed in Settings › Network › Locations"); return }
            favourites.remove(f, d => {
                if (d.removed) toast.show(f.name + " removed from Favourites", { action: "Undo", run: () => favourites.save(d.removed, d => { if (words) panel.made().begin(favourites.list.find(p => p.key === d.saved.key), words) }) })
            })
        }
        function makePlace(f) {
            favourites.makePlace(f, d => toast.show(d.name + " can now be used for reminders",
                                                    { action: "Undo", run: () => favourites.unmakePlace(d.name, d.previous) }))
        }
        // A row of the sidebar's: a favourite has a key
        function drop(p) {
            if (p.places) { keep.remove(p); return }
            if (p.key) { unsave(p); return }
            const at = lookup.recents.findIndex(r => lookup.same(r, p))
            if (at >= 0) forget([at], "Removed from Recents")
        }
        function dropRow(i) {
            if (charge.place >= 0 && route.spot < 0) { charge.remove(); return }
            if (route.open && !route.picking && !services.on && stops.rows.row.kind === "place") { stops.remove(i); return }
            if (route.open || services.on) return keys.pass
            const row = rows.at(i)
            if (!row || !row.place) return keys.pass
            if (!row.place.empty) drop(row.place)
        }
        // On its way out, what is written in the panel first on the disk
        function quit() { place.close(); draft.quit() }

        // `maps open geo:…` and a geo: link clicked in another app
        function link(uri) {
            if (route.picking) route.cancel()       // the place itself is asked for, not a route's end
            linker.ask(lookup.args("link", "--", uri), (to, error) => {
                if (!to) toast.show(error || "This link has no location.", { danger: true })
                else if (to.find) search.find(to.find, to.lat === null ? null : to)
                else { lookup.here(Object.assign({ exact: true }, to)); map.toPlace(lookup.place) }
            })
        }
        Lookup { id: lookup; onShown: p => map.toPlace(p) }
        Favourites { id: favourites; lookup: lookup; onFailed: why => toast.show(why, { danger: true }) }
        SavedRoutes { id: trips; favourites: favourites; onFailed: why => toast.show(why, { danger: true }) }
        RouteKeep {
            id: keep
            route: route; saved: trips; hands: stops; toast: toast; under: content.parent; look: win.look; behind: content
            onClosed: if (keys.navShown && !keys.listShown) nav.forceActiveFocus(); else map.forceActiveFocus()
        }
        Route {
            id: route
            lookup: lookup
            onFound: if (way) map.toBox(way.box)
            onPick: { win.pointed = -1; search.field.text = ""; lookup.close(); keys.toList(); search.field.forceActiveFocus() }
        }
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
                sheet: sheet; sidebar: nav; list: map; view: null; search: search.field; goTo: jump
                marks: false
                navCount: win.navCount; navIndex: win.navIndex
                onNavPicked: i => { if (route.picking) win.pointed = i; else win.goNav(i) }
                does: ({
                    move: d => map.pan(0, d),
                    close: () => {
                        if (route.picking) route.cancel(); else if (stops.closeTile()) return
                        else if (lookup.place) lookup.close()
                        else if (services.on) services.close()
                        else if (route.open) route.close()
                        else if (here.shown) here.clear()
                        else if (address.visible) address.skip()
                        else return keys.pass
                    },
                    copy: () => { if (lookup.place) win.copy(card.item.fullAddress, "Address") },
                    rename: () => win.keepPlace(),          // one not saved yet gets its name as it is
                    "delete": () => charge.place >= 0 ? charge.remove() : win.favourite && (win.favourite.saved || win.favourite.which) ? win.unsave(win.favourite) : keys.pass,
                    undo: () => toast.act(),
                    "new": () => { if (route.open) stops.add(); else stops.start(lookup.place) },
                    // With a route the numbers are its ways, not the places over them in the sidebar
                    views: i => { if (!nav.steps) return keys.pass; stops.rows.pick(i) },
                    reload: () => { map.reload(); lookup.read(); if (route.trouble) route.ask(); else if (route.plan) route.plan.again(); if (services.trouble) services.search(); else if (services.moreTrouble) services.tell() },
                    settings: () => settings.made().open(),
                    quit: () => win.quit()
                })
                navDoes: ({
                    "delete": i => win.dropRow(i), views: i => keys.does.views(i), rename: () => win.rows.onMore ? keys.pass : win.keepPlace(),
                    open: i => { if (nav.steps && stops.rows.enter()) return; if (win.onTrip) { win.openTrip(win.onTrip); return } if (nav.own && !route.open && win.rows.onMore) { win.enterMore(); return } if (win.blank && !route.open) { win.askAddress(win.blank); return } if (!route.picking || win.pointed < 0) return keys.pass; win.goNav(win.pointed) }
                })
                own: Object.assign({
                    f: () => win.keepPlace(),
                    "⇧R": () => stops.start(lookup.place),
                    "⇧H": () => stops.goHome(),
                    "⇧L": () => win.goHere(),
                    m: () => { if (!route.open) return keys.pass; route.turnMode() },
                    b: () => { if (!route.open) return keys.pass; route.swap() },
                    "<": () => { if (!route.charged) return keys.pass; stops.rows.charged(); Prefs.setCarStart(Prefs.carStart - 5) },
                    ">": () => { if (!route.charged) return keys.pass; stops.rows.charged(); Prefs.setCarStart(Prefs.carStart + 5) },
                    "⇧N": () => { if (!route.plan || !route.plan.found) return keys.pass; charge.addAll() },
                    "⇧X": () => stops.change() ? undefined : keys.pass,
                    "⇧W": () => { if (!route.charged) return keys.pass; stops.rows.charged(); Prefs.setWinter(!Prefs.winter) },
                    w: () => card.item ? card.item.openWebsite() : keys.pass,
                    "←": () => map.pan(-1, 0), "→": () => map.pan(1, 0),
                    "+": () => map.zoomBy(1), "=": () => map.zoomBy(1), "-": () => map.zoomBy(-1),
                    "⌘+": () => map.zoomBy(1), "⌘=": () => map.zoomBy(1), "⌘-": () => map.zoomBy(-1),
                    "0": () => map.toOpened(), "⌘0": () => map.toOpened(),
                    t: () => win.turnLight(),
                    a: () => win.searchArea(),
                    "⇧O": () => { if (!services.on) return keys.pass; services.openOnly = !services.openOnly },
                    e: () => stops.rows.turnChargers(), "⇧S": () => stops.rows.turnSteps() ? undefined : keys.pass,
                    "⇧T": () => traffic.toggle(),
                    "⇧P": () => { if (!chargers.on) return keys.pass; chargers.turnPower() },
                    "⇧C": () => { if (!chargers.on) return keys.pass; chargers.turnPlug() }
                }, stops.suggestKeys)
                // The route's two in the sidebar too, where its switch and button are
                navOwn: Object.assign({ f: own.f, "⌥↑": () => stops.move(-1) || nav.own && win.rows.step(-1) ? undefined : keys.pass, "⌥↓": () => stops.move(1) || nav.own && win.rows.step(1) ? undefined : keys.pass, "⇧H": own["⇧H"], "⇧L": own["⇧L"], m: own.m, b: own.b, "<": own["<"], ">": own[">"], "⇧W": own["⇧W"], "⇧N": own["⇧N"], "⇧X": own["⇧X"], e: own.e, "⇧S": own["⇧S"], "⇧T": own["⇧T"], "⇧P": own["⇧P"], "⇧C": own["⇧C"], a: own.a, "⇧O": own["⇧O"] }, stops.suggestKeys)
                ownRepeats: ["+", "=", "-", "⌘+", "⌘=", "⌘-"]
            }

            MapsSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : route.open || services.on ? 300 : 240
                Layout.fillWidth: keys.onePane
                z: 1
                c: win.look
                favourites: favourites; rows: win.rows; route: route; keep: keep; index: win.navIndex
                onSaveAsked: keep.ask(null)
                onFocusChanged: if (!focus) win.rows.stood = ""
                chargers: chargers; routeRows: stops.rows; services: services; ideas: stops.ideas; traffic: traffic
                onRoutePicked: (kind, i) => { stops.rows.click(kind, i); if (keys.onePane) keys.toList() }
                onPicked: i => { win.goNav(i); if (win.onTrip) win.openTrip(win.onTrip); if (services.on && lookup.place) lookup.remember(lookup.place); if (win.blank && !route.open) win.askAddress(win.blank); else if (keys.onePane) keys.toList() }
                onStopRemoved: i => stops.remove(i); onStopAsked: win.askStop(); onReturnAsked: stops.goBack(); onChargingAsked: charge.addAll()
                onTurned: list => { win.rows.stood = ""; win.rows.turn(list) }
                onMenuAsked: (p, recent, at) => menu.made().openFor(p, recent, nav, nav.mapFromItem(null, at.x, at.y))
            }
            MapView {
                id: map
                visible: keys.listShown
                focus: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                light: win.light
                home: favourites.usual("home"); homeKnown: favourites.known
                // The card at the left, or in a narrow window at the foot, over the map's © button
                readonly property bool slim: width < 640
                // The picked place's own mark is highlighted, a charging point's or a favourite's; the pin is for one that has none
                pin: chargers.mark || services.mark || picked ? null : lookup.place
                picked: win.favourite && (win.favourite === win.herePlace ? !here.spot.rough : marks.some(m => m.key === win.favourite.key)) ? win.favourite.key : ""
                way: route.way && !route.picking ? { lines: route.routes.concat(route.picked.shown ? route.picked.others.map(o => o.way) : []).map(r => r.line), index: route.index } : null
                ends: route.open ? Stops.marks(route.places).map(m => ({ lng: m.place.lng, lat: m.place.lat, letter: m.letter, end: m.end,
                    // Clear of the mark the place has of its own: a charging point's is the higher
                    beside: chargers.marked(m.place) ? 33 : favourites.of(m.place) ? 29 : 0 })) : null
                step: route.way && route.step >= 0 ? route.way.steps[route.step] : null
                // Not a saved charging point's while it is the picked one of the layer's, which has one of its own
                marks: favourites.list.filter(f => !(chargers.mark && f === win.favourite) && f !== win.herePlace)
                    .map(f => ({ key: f.key, name: f.name, glyph: Icons.g(f.glyph || "map-pin"), lng: f.lng, lat: f.lat })).concat(stops.nears)
                here: !here.spot ? null : Object.assign({}, here.spot, { name: win.herePlace ? win.herePlace.name : here.spot.place, key: win.herePlace ? win.herePlace.key : "" })
                seeking: here.busy
                onHereAsked: win.goHere()
                wordsTop: hereCard.visible ? hereCard.y + hereCard.height + 12 : under
                // Where the cards under the search begin: under the rows of buttons that didn't fit beside it too
                readonly property real under: 68 + (sieve.visible && sieve.under ? 52 : 0) + (bar.visible && bar.under ? 52 : 0)
                coverLeft: lookup.place && !slim ? card.x + card.width : 0
                coverFoot: lookup.place && slim ? height * 0.45 + creditRoom : chip.visible ? height - chip.y - 30 : 0
                chargers: chargers.marks; chargerCredits: chargers.credits; layered: chargers.on; charger: chargers.mark
                services: services.marks || stops.ideas && stops.ideas.marks; service: services.mark || stops.ideas && stops.ideas.mark
                onServiceAsked: (id, spot) => stops.ideas && stops.ideas.pickId(id) || win.goService((services.found || []).find(p => p.id === id), true)
                onLightAsked: win.turnLight()
                onChargersAsked: stops.rows.pressChargers()
                // A right click on a favourite's mark: its row's menu, also on the picked charging point's, which is there in its stead
                onChargerAsked: (at, spot) => {
                    const m = chargers.mark
                    if (route.picking) stops.give(route.pointAt(at)); else if (stops.opens(at)) return
                    else if (spot && win.favourite && m && m[0] === at.lng && m[1] === at.lat) menu.made().openFor(win.favourite, false, map, spot)
                    else { chargers.pick(at); map.clear(at) }
                }
                onMarkAsked: (key, spot) => {
                    const f = favourites.list.find(f => f.key === key)
                    if (!f) { stops.openNear(key); return }
                    if (route.picking) stops.give(f)
                    else if (spot) menu.made().openFor(f, false, map, spot)
                    else win.goFavourite(f, true)
                }
                onAsked: at => { if (route.picking) { stops.give(route.pointAt(at)); return } if (stops.closeTile()) return; map.clear(at); lookup.here(at) }
                onWayAsked: i => stops.rows.pick(i)
                AppFloatCard {
                    id: opener
                    c: win.look
                    visible: !keys.navShown
                    x: 16; y: 16; width: 44; height: 44
                    AppIconButton {
                        anchors.centerIn: parent
                        c: win.look; width: 36; height: 36; glyphSize: 20; hitSize: 40
                        glyph: "panel-left"; tip: "Show sidebar"; keys: "Tab"
                        onClicked: keys.toSidebar()
                    }
                }
                Loader {
                    id: card
                    // Made with the first place picked, and kept
                    readonly property bool wanted: !!lookup.place
                    onWantedChanged: if (wanted) active = true
                    active: false
                    visible: !!lookup.place && !search.open
                    x: map.slim ? 12 : 16
                    y: map.slim ? map.height - map.creditRoom - height : map.under + 2
                    // At the foot of a low window it would come up to the zoom buttons: beside them there
                    width: !map.slim ? 340 : map.height * 0.55 - map.creditRoom < map.toolsFoot + 8 ? map.width - x - map.toolsRoom : map.width - 24
                    sourceComponent: PlaceCard {
                        c: win.look
                        lookup: win.its.lookup; favourite: win.favourite; chargers: win.its.chargers
                        onSaveAsked: win.keepPlace()
                        onRouteAsked: stops.start(lookup.place)
                        stoppable: stops.addable; onStopAsked: stops.add()
                        brief: map.slim
                        room: map.slim ? map.height * 0.45 : map.height - card.y - map.creditRoom - 6
                        onCopied: (text, what) => win.copy(text, what)
                    }
                }
                ChargerFilter {
                    id: sieve
                    c: win.look
                    chargers: chargers
                    visible: chargers.on && !search.open
                    // Beside the zoom buttons, or under the search where that leaves no room
                    readonly property bool under: search.x + search.width + 12 + width + map.toolsRoom > map.width
                    x: under ? 16 : map.width - map.toolsRoom - width
                    y: under ? 68 : 16
                }
                ServiceBar {
                    id: bar
                    c: win.look
                    services: services
                    visible: services.on && !search.open
                    readonly property real side: search.x + search.width + 12
                    room: (under ? map.width - 16 : (sieve.visible && !sieve.under ? sieve.x - 12 : map.width) - side) - (sieve.visible && !sieve.under ? 0 : map.toolsRoom)
                    // Beside the search, or under it (and the chargers' filter) where that leaves no room
                    readonly property bool under: (sieve.visible && !sieve.under ? sieve.x - 12 : map.width - map.toolsRoom) - side < 440
                    x: under ? 16 : side
                    y: !under ? 16 : sieve.visible && sieve.under ? 120 : 68
                    onZoomAsked: win.searchArea()
                    onClosed: { if (services.mark) lookup.close(); services.close() }
                }
                ChargerNote {
                    c: win.look
                    id: note
                    chargers: chargers; map: map; listed: stops.rows.charging
                    visible: words !== "" && !map.failed && !search.open && !hereCard.visible
                    // Under the search and the filter, clear of the zoom buttons
                    room: map.width - 16 - map.toolsRoom
                    x: sieve.under ? 16 : Math.min((map.width - width) / 2, map.width - map.toolsRoom - width)
                    y: map.under
                }
                HereCard {
                    id: hereCard
                    c: win.look
                    here: here
                    visible: here.words !== "" && !lookup.place && !search.open
                    x: 16; y: map.under + 2
                    width: Math.min(340, map.width - x - map.toolsRoom)
                    onSettingsAsked: settings.made().open()
                }
                HomeWorkCard {
                    id: address
                    c: win.look
                    lookup: lookup; favourites: favourites
                    view: map.view
                    free: !lookup.place && !route.open && !search.open && !here.words
                    x: 16; y: map.under + 2
                    width: Math.min(340, map.width - x - map.toolsRoom)        // the search's, clear of the zoom buttons
                    room: map.height - y - map.creditRoom - 6
                    onGiven: (which, place, move) => win.giveAddress(which, place, move)
                    onRemoved: which => win.takeAddress(which)
                    onClosed: if (!nav.activeFocus && !search.field.activeFocus && !win.editing && !(settings.item && settings.item.visible)) map.forceActiveFocus()
                }
                RouteChip {
                    id: chip
                    c: win.look
                    route: route; ideas: stops.ideas
                    visible: route.open && !keys.navShown && !(map.slim && card.visible)
                    x: map.slim ? 12 : 16; y: map.height - Math.max(60, map.creditRoom) - height
                    room: map.width - x - map.toolsRoom       // a low window has the buttons down to it
                    onOpened: keys.toSidebar()
                    onAddAsked: win.askStop(); onReturnAsked: stops.goBack(); onChargingAsked: charge.addAll()
                }
                SearchBox {
                    id: search
                    c: win.look
                    lookup: lookup; favourites: favourites
                    view: map.view
                    x: opener.visible ? 68 : 16; y: 16
                    width: Math.min(opener.visible ? 340 - 52 : 340, map.width - x - map.toolsRoom)
                    room: map.height - y - map.creditRoom - 6
                    hint: route.picking ? (route.picking === "stop" ? "Where to stop? Or click the map" : route.picking === "from" ? "Where from? Or click the map" : "Where to? Or click the map") : "Search for a place or address"
                    routes: !route.open
                    offers: route.picking ? (route.picking === "from" ? [{ name: "My location", kind: "", brief: "", glyph: "locate-fixed", here: true, lat: 0, lng: 0 }] : []).concat(favourites.list.filter(f => f.which && !route.unfit(f))) : []
                    kinds: route.picking ? [] : services.kinds; kindsOf: route.picking ? null : services.named; kindUse: kindUse
                    tripsOf: route.picking ? null : trips.named; onTripPicked: d => { keys.toList(); win.openTrip(d) }
                    onKindPicked: kind => { kindUse.count(kind); win.startServices(kind) }
                    onRouteAsked: stops.start(null)
                    onPicked: place => { if (route.picking) { stops.give(place); return } keys.toList(); if (place.key) win.goFavourite(place); else lookup.pick(place) }
                }
            }
        }
        PlaceJump { id: jump; c: win.look; win: win; keys: keys; search: search; favourites: favourites; trips: trips; services: services; kindUse: kindUse; route: route }
        // Made when first opened: hidden at the start, they would only hold up the first frame
        AppLater {
            id: menu
            under: content.parent
            PlaceMenu {
                c: win.look
                onAddressAsked: which => win.askAddress(which)
                onEdited: f => f.places ? keep.ask(f) : panel.made().begin(f)
                onOpened: d => win.openTrip(d)
                onPlaceAsked: f => win.makePlace(f)
                onRemoved: p => win.drop(p)
                onCleared: win.forget(lookup.recents.map((r, i) => i), "Recents cleared")
            }
        }
        AppLater {
            id: panel
            under: content.parent
            FavouritePanel {
                c: win.look
                behind: win.its.content
                onSaved: (given, target, said) => win.save(given, target, said)
                onRemoved: (f, words) => win.unsave(f, words)
                onClosed: if (keys.navShown && !keys.listShown) nav.forceActiveFocus(); else map.forceActiveFocus()
            }
        }
        AppLater {
            id: settings
            under: content.parent
            SettingsPanel {
                c: win.look
                behind: win.its.content
                favourites: win.its.favourites
                onAddressAsked: which => { settings.item.close(); win.askAddress(which) }
                onCarAsked: { settings.item.close(); car.made().begin() }
                onClosed: if (keys.navShown && !keys.listShown) nav.forceActiveFocus(); else map.forceActiveFocus()
            }
        }
        AppLater {
            id: car
            under: content.parent
            CarPanel {
                c: win.look
                behind: win.its.content
                onSaved: was => toast.show(Prefs.car.name + " saved", { action: "Undo", run: () => Prefs.putCar(was) })
                onRemoved: was => toast.show("Your car removed", { action: "Undo", run: () => Prefs.putCar(was) })
                onClosed: if (keys.navShown && !keys.listShown) nav.forceActiveFocus(); else map.forceActiveFocus()
            }
        }
        AppLater {
            id: hereAsk
            under: content.parent
            HereAsk {
                here: win.its.here
                c: win.look
                behind: win.its.content
                onClosed: map.forceActiveFocus()
            }
        }
        KeySheet {
            id: sheet
            z: 1
            c: win.look
            onShownChanged: win.keysSeen = true
            groups: win.keysSeen ? keyHelp.groups : []
        }
        AppToast { id: toast; z: 2; c: win.look }
    }

    // Where the map was is what stays after the user's own close too: a map opens where one left it, without the card
    AppPlace {
        id: place
        name: "maps"
        readonly property var closed: ({ view: map.told, shade: win.shade, mode: route.mode, chargers: chargers.everywhere, traffic: traffic.on })
        state: Object.assign({ place: lookup.place ? Object.assign({}, lookup.place, { details: undefined }) : null, route: route.kept, saved: keep.key, side: stops.rows.side, service: services.on ? services.kind.id : "" }, closed)
        rest: closed
        onLoaded: kept => {
            if (kept) {
                win.shade = ["light", "dark"].includes(kept.shade) ? kept.shade : ""
                chargers.everywhere = kept.chargers === true && kept.besides !== true       // besides: before #6077 a route's turned it on
                traffic.on = kept.traffic !== false
                if (route.modes.includes(kept.mode)) route.mode = kept.mode
            }
            map.place(kept ? kept.view : null)
            traffic.ready = true
            if (kept) route.restore(kept.route)
            if (route.open && typeof kept.saved === "string") keep.key = kept.saved
            if (route.open && stops.rows.sides.includes(kept.side)) stops.rows.side = kept.side
            if (kept && kept.service && !route.picking) Qt.callLater(() => services.begin(kept.service))
            if (kept && kept.place) { lookup.set(kept.place); lookup.read() }
        }
    }
    // A name or a note being written, back after a crash or a restart
    AppDraft {
        id: draft
        name: "maps"
        value: panel.item && panel.item.unsaved || win.saving
        ready: !win.editing && !win.saving
        put: kept => { panel.made().begin(kept.target, kept.said); return true }
        leave: () => { place.leave(); draft.quit() }
        onFailed: why => toast.show(why, { danger: true })
    }
    IpcHandler {
        target: "maps"
        // `maps at LAT,LNG[,ZOOM]`, and the tests: where to
        function go(lat: real, lng: real, zoom: real): bool { return map.goTo({ lat: lat, lng: lng, zoom: zoom }, 1600) }
        // `maps open WORDS`: the first place they find; `maps geo:…`
        function find(text: string): void { if (route.picking) route.cancel(); keys.toList(); search.find(text) }
        function link(uri: string): void { keys.toList(); win.link(uri) }
        // `maps show PLACE`, the Launcher's: a place as `maps search --json` or `maps favourites --json` gives it.
        // Not named show: qs takes that for its own subcommand
        function card(json: string): void {
            let p = null
            try { p = JSON.parse(json) } catch (e) {}
            if (!p || typeof p.name !== "string" || typeof p.lat !== "number" || typeof p.lng !== "number") return
            if (route.picking) route.cancel()
            keys.toList()
            // Until favourites.py has answered the list is the last time's, and p is newer: the Launcher has just read it
            if (p.key) win.goFavourite(favourites.loaded && favourites.list.find(f => f.key === p.key) || p); else lookup.pick(p)
        }
        // `maps routes open NAME`: a saved route, by its name or key
        function trip(which: string): void { if (route.picking) route.cancel(); keys.toList(); keep.openNamed(which) }
        function openSettings(): void { settings.made().open() }
        // The panel of the user's electric car
        function openCar(): void { car.made().begin() }
        function openCarList(): void { if (tests && car.item && car.item.visible) car.item.choose() }
        // `maps address home|work`, and Settings › Network › Locations: asks for it
        function address(which: string): void { if (["home", "work"].includes(which)) win.askAddress(which) }
        // The services of a kind (lib/kinds.json) in the view, as its button in the empty search: for the tests and pictures
        function kind(id: string): void { const k = services.kinds.find(k => k.id === id); if (k) { if (route.picking) route.cancel(); win.startServices(k) } }
        // The locate button, for the tests alone (MAPS_TESTS): a shell isn't to find out where the user is
        readonly property bool tests: Quickshell.env("MAPS_TESTS") === "1"
        function locate(): void { if (tests) win.goHere() }
        // A right click on a favourite's mark, as the page tells of it: the tests have no page
        function markMenu(name: string): void {
            const m = tests ? map.marks.find(m => m.name === name) : null
            if (m) map.heard({ mark: m.key, menu: { x: map.width / 2, y: map.height / 2 } })
        }
        // A click on a charging point's mark
        function chargerMark(lat: real, lng: real): void { if (tests) map.heard({ charger: { lat: lat, lng: lng } }) }
        function trafficMark(id: string): void { if (tests) map.heard({ traffic: id }) }     // a disturbance's, and on its road
        function trafficRoad(id: string, lat: real, lng: real): void { if (tests) map.heard({ traffic: id, on: { lat: lat, lng: lng } }) }
        function panelRemove(): void { if (tests && win.editing) panel.item.remove() }
        // The way between two points, by "car", "bike" or "foot" (the tests; `maps route` tells it in the terminal)
        function way(fromLat: real, fromLng: real, toLat: real, toLng: real, mode: string): void {
            lookup.close()
            route.go(mode)
            route.open = true
            route.from = route.pointAt({ lat: fromLat, lng: fromLng })
            route.begin(route.pointAt({ lat: toLat, lng: toLng }))
            route.name(route.from)
        }
        function creditsPress(): void { if (tests) { if (map.foot.open) map.foot.shut(); else map.foot.show(true) } }     // the © button's click
        function handMove(lat: real, lng: real): void { if (tests) map.heard({ view: { lat: lat, lng: lng, zoom: map.view.zoom }, by: 0 }) }
        function back(): void { stops.goBack() }         // Return to start's click
        // Where it is and what it shows, as JSON
        function where(): string {
            return JSON.stringify(Object.assign({ drawn: map.drawn, credits: { open: map.foot.open, lines: map.foot.lines.length, room: map.creditRoom }, light: win.light, place: lookup.place,
                                                  chargers: { on: chargers.on, count: chargers.sites ? chargers.sites.length : -1, power: Prefs.power, plug: Prefs.plug, abroad: note.abroad, credits: chargers.credits.map(t => t.text), mark: chargers.mark, marks: tests ? (chargers.marks || []).slice(0, 20) : null,
                                                      trouble: chargers.trouble, card: chargers.card, beside: chargers.listed ? chargers.listed.map(p => [p.name, p.metres]) : null }, busy: lookup.busy,
                                                  favourite: win.favourite ? win.favourite.name : "", picked: map.picked, pin: !!map.pin, marks: map.marks.map(m => m.name), favourites: favourites.list.map(f => f.name),
                                                  asking: address.visible ? address.which : "",
                                                  services: services.told(tests), traffic: traffic.told(tests),
                                                  // Where the user is never comes out here, only what is said of it; nor the view that shows it (map.told)
                                                  here: { busy: here.busy, asks: here.service, words: here.words, shown: !!here.spot, place: here.spot ? here.spot.place : "" }, found: win.finder.open ? win.finder.shown.map(p => p.name) : [], index: win.finder.index,
                                                  route: route.open ? stops.told() : null, saved: route.open ? keep.told() : null, routes: trips.list.map(d => d.name) }, tests ? map.view : map.told))
        }
    }
    AppReload {}
}
