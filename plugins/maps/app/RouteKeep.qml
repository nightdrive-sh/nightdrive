import QtQuick
import qs.kit

// An open route and the saved ones (#6083): which of them it is, whether it has been changed since, and what the window does to them:
// saved, renamed, opened and removed, the last with an Undo. Opened, a route is found anew, and what is otherwise than when it was
// saved is told (news, shown by RouteNews) and left to the user: nothing of it is changed by itself.
Item {
    id: root
    required property QtObject route
    required property QtObject saved    // SavedRoutes
    required property QtObject hands    // RouteHands
    required property Item toast
    required property Item under        // where the panel goes
    required property QtObject look
    property Item behind: null
    signal closed()                     // the panel

    property string key: ""             // the saved one that is open, "" for none
    readonly property var doc: route.open ? saved.list.find(d => d.key === key) || null : null
    // The route as it would be saved, null while it can't be: an end is missing, or is where the computer happened to be
    readonly property var now: {
        const k = route.kept
        if (!k) return null
        const car = route.mode === "car" && Prefs.car !== null
        return { places: [k.from].concat(k.stops, [k.to]), mode: route.mode, pick: k.pick || null, start: car ? Prefs.carStart : null, winter: car ? Prefs.winter : null }
    }
    readonly property bool altered: !!doc && !!now && (sign(now) !== sign(doc) || charged(now) && charged(doc) && (now.start !== doc.start || now.winter !== (doc.winter === true)))
    // Saved or open without a car, the charge is nobody's, and no difference
    function charged(d) { return d.start !== null && d.start !== undefined }
    // What makes it that route. Names come after the places
    function sign(d) {
        return JSON.stringify([d.mode, d.places.map(p => [p.lat.toFixed(5), p.lng.toFixed(5), p.charge ? [p.charge.to, p.charge.kw] : 0, p.near ? p.near.name : 0]), d.pick ? d.pick.hold : 0])
    }
    Connections { target: root.route; function onTripChanged() { root.key = ""; root.leave() } function onBegun() { root.key = ""; root.leave() } }
    // The panel is of the open route: another one opened meanwhile (the Launcher) isn't saved by the name given for that
    property bool own: false
    function leave() { if (own && asking) panel.item.cancel() }

    // The name offered: both ends, or of one that comes back, the start and where it goes
    function title() {
        const goal = route.picked.goal, back = route.same(route.from, route.to)
        return (route.from.name + " → " + (back && goal ? goal.name + " and back" : route.to.name)).slice(0, 200)
    }
    // d: one of the list to be named otherwise; without it, the open route
    // words: a name already written, which couldn't be saved
    function ask(d, words) {
        own = !d || !!doc && d.key === doc.key
        if (!own) { panel.made().begin(d, words || d.name, false); return }
        if (route.picking) return
        if (!now) { toast.show(route.places.some(p => p && p.now) ? "A route from My location can't be saved. Choose another place there" : "There is no route to save yet"); return }
        panel.made().begin(doc, words || (doc ? doc.name : title()), altered)
    }
    // As the panel gives it: d null for a new one. The route goes along when the open one is that
    function put(d, name) {
        // One as it was saved is only named: the route itself may have been changed on another computer since
        const whole = !d || own && altered, trip = route.trip
        if (whole && !now) return
        const was = !d ? null : whole ? plain(d) : { key: d.key, name: d.name }
        const way = route.way ? { seconds: Math.round(route.way.seconds), metres: Math.round(route.way.metres) } : null
        const given = whole ? Object.assign({}, now, { way: way, enough: route.charged && !!way ? !route.plan || !route.plan.needed : null }) : {}
        if (whole && d && !charged(now)) { given.start = d.start; given.winter = d.winter }     // no car here: the other computer's stays
        saved.save(Object.assign(d ? { key: d.key } : {}, { name: name }, given), r => {
            if (!d && route.open && route.trip === trip) key = r.saved.key
            toast.show(d ? "Saved" : r.saved.name + " saved to Routes", { action: "Undo", run: () => was ? saved.save(was) : saved.remove(r.saved.key) })
        }, () => { if (!asking && (!own || route.open && route.trip === trip)) ask(d, name) })
    }
    function remove(d) {
        saved.remove(d.key, r => { if (r.removed) toast.show(d.name + " removed from Routes", { action: "Undo", run: () => saved.save(r.removed) }) })
    }
    function plain(d) { const q = Object.assign({}, d); delete q.glyph; delete q.kind; delete q.brief; return q }

    function open(d) {
        if (route.picking) route.cancel()
        hands.clear()
        route.reopen(d)
        if (!route.open) { toast.show("This route can't be opened", { danger: true }); return }
        key = d.key
        charge(d)
    }
    // The charge it was saved with is the car's again: the settings' own, as when it is changed by < and >, so it is told
    function charge(d) {
        const start = Prefs.carStart, winter = Prefs.winter
        if (!route.charged || d.start === null || d.start === start && (d.winter === true) === winter) return
        const words = (d.start !== start ? ["Charge at the start " + d.start + " %"] : []).concat((d.winter === true) !== winter ? ["Winter " + (d.winter ? "on" : "off")] : [])
        set(d.start, d.winter === true)
        toast.show(words.join(", ") + ", as saved", { action: "Undo", run: () => set(start, winter) })
    }
    function set(start, winter) { if (Prefs.carStart !== start) Prefs.setCarStart(start); if (Prefs.winter !== winter) Prefs.setWinter(winter) }
    // `maps routes open`, the Launcher's: by its key or its name
    function openNamed(which) {
        if (!saved.loaded) { saved.then = () => openNamed(which); return }
        const d = saved.find(which)
        if (d) open(d); else toast.show("No saved route called " + which, { danger: true })
    }

    // What is otherwise now: [{ glyph, text, stop: the route's place it is of, or -1, fold: the row that tells more }]. Road works have
    // a row of their own (RouteFolds)
    readonly property int least: 300                    // seconds, or a twentieth of the way: less is no news
    readonly property var news: {
        if (!route.open || route.picking || !route.way) return []
        const out = [], charge = hands.charge, points = hands.chargers
        if (doc && !altered && doc.way) {
            const more = route.way.seconds - doc.way.seconds
            if (Math.abs(more) >= Math.max(least, doc.way.seconds / 20)) out.push({ glyph: "clock", more: more, stop: -1, fold: "" })
        }
        if (route.charged) route.places.forEach((p, i) => {
            if (!p || !p.charge) return
            const at = points.spot(p), now = points.now(at)
            if (points.isGone(at)) out.push({ glyph: "ev-charger", text: p.name + " is no longer listed as a charging point", stop: i, fold: "" })
            else if (now && now.state === "broken") out.push({ glyph: "ev-charger", text: p.name + " is out of order", stop: i, fold: "" })
        })
        if (doc && !altered && doc.enough === true && route.plan && route.plan.needed) out.push({ glyph: "battery-warning", text: "The charging saved isn't enough now", stop: -1, fold: "charging" })
        return out
    }
    function told() { return { key: key, name: doc ? doc.name : "", altered: altered, news: news.map(n => n.text || "way " + n.more) } }

    AppLater {
        id: panel
        under: root.under
        RouteNamePanel {
            c: root.look
            behind: root.behind
            onGiven: (d, name) => root.put(d, name)
            onRemoved: d => root.remove(d)
            onClosed: root.closed()
        }
    }
    readonly property bool asking: panel.item !== null && panel.item.visible
}
