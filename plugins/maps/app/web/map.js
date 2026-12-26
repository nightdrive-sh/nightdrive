// The map: what is asked of it is `maps` below, and what it tells goes to `tell`. The window's page (page.js) and Companion's
// Maps view (config/companion/web/mapsmap.js) both have it, so nothing here knows which one it is in.
import * as maplibregl from './vendor/maplibre-gl.mjs'
import { style } from './style.js'
import { clearPill, drawEnds, drawMarks, lookMarks, markOf, pickMark, pinOf, zoomMarks } from './marks.js'
import { chargerAt, drawPills, redrawChargers, setCharger, setChargers } from './chargers.js'
import { redrawHere, setHere } from './here.js'
import { OTHER, redraw, setRoute, setStep } from './route.js'
import { answerCounts, redrawCounts } from './gather.js'
import { drawServices, redrawServices, serviceAt, setService, setServices } from './services.js'
import { drawTraffic, redrawTraffic, setIncident, setTraffic, trafficAt } from './traffic.js'

let tell = () => {}, box = null, more = {}
let map = null, look = null, pinned = null, marks = [], ends = null

const place = () => {
    const c = map.getCenter()
    return { lng: c.lng, lat: c.lat, zoom: map.getZoom() }
}

// A double click zooms in where it is (⇧: out). Told from two clicks here, not by the page's dblclick: whether
// QtWebEngine counts two clicks as one depends on the events' own times
// One alone asks what is there, once no second can come any more
const TWICE = 350      // ms
let last = null, alone = 0
function clicked(e) {
    const now = performance.now(), { x, y } = e.point
    const second = last && now - last.at < TWICE && Math.hypot(x - last.x, y - last.y) < 8
    clearTimeout(alone)
    last = second ? null : { at: now, x, y }
    if (second) map.easeTo({ zoom: map.getZoom() + (e.originalEvent.shiftKey ? -1 : 1), around: e.lngLat, duration: 300 })
    else alone = setTimeout(asked, TWICE, e.point, e.lngLat, markOf(e.originalEvent.target))
}
// What a click asks about: the place whose dot or name is under it, by its id in OpenStreetMap, else the point itself
// right: a right click, which on a favourite's mark asks for its menu, there. The picked charging point's pill may stand for
// that mark, so a charger's says it too
const NAMED = ['poi-dot', 'poi', 'station']
function asked({ x, y }, at, mark, right = false) {
    const menu = right ? { x, y } : null
    if (mark) return tell({ mark, menu })
    const service = serviceAt(map, { x, y })
    if (service) return service.group || tell({ service: service.id, menu })
    const charger = chargerAt(map, { x, y })
    if (charger) return charger.group || tell({ charger, menu })
    const incident = trafficAt(map, { x, y })
    if (incident) return tell({ traffic: incident.id, on: incident.road ? { lng: at.wrap().lng, lat: at.lat } : null })
    // Another way there than the one picked
    const way = map.getLayer(OTHER) && map.queryRenderedFeatures([[x - 6, y - 6], [x + 6, y + 6]], { layers: [OTHER] })[0]
    if (way) return tell({ way: way.properties.i })
    const layers = NAMED.filter(id => map.getLayer(id))
    const f = map.queryRenderedFeatures([[x - 5, y - 5], [x + 5, y + 5]], { layers })[0]
    at = at.wrap()          // a map moved over the date line counts on past 180
    const said = { lng: at.lng, lat: at.lat, zoom: map.getZoom(), id: '', name: '' }
    // The tiles' ids (Planetiler's): OpenStreetMap's own, and its type as the last digit
    const type = f && ' NWR'[f.id % 10]
    if (type && type !== ' ') {
        const c = new maplibregl.LngLat(...f.geometry.coordinates).wrap()
        Object.assign(said, { lng: c.lng, lat: c.lat, id: type + Math.floor(f.id / 10), name: f.properties['name:' + look.lang] || f.properties.name || '' })
    }
    tell({ asked: said })
}

// The picked place's pin: an element over the map, which a new style (light, dark) doesn't take away
let pin = null
function drawPin(at) {
    if (pin) pin.remove()
    pin = map && at ? pinOf(at, look).addTo(map) : null
}

function open(view) {
    map = new maplibregl.Map({
        container: box, style: style(look, look.font, look.lang), center: [view.lng, view.lat], zoom: view.zoom,
        minZoom: 1.5, maxZoom: 20, attributionControl: false, keyboard: false, fadeDuration: 150,
        doubleClickZoom: false,         // clicked() above
        // North stays up: nothing here turns it back yet
        dragRotate: false, pitchWithRotate: false, touchPitch: false, ...more
    })
    answerCounts(map, () => look)
    map.touchZoomRotate.disableRotation()
    map.scrollZoom.setWheelZoomRate(1 / 200)        // a mouse's notch: a fifth of a zoom level, not a tenth
    map.on('click', clicked)
    map.on('contextmenu', e => { clearTimeout(alone); asked(e.point, e.lngLat, markOf(e.originalEvent.target), true) })
    map.on('style.load', () => { drawPills(map, look); drawServices(map, look); drawTraffic(map, look); redraw(map); redrawHere(map); redrawChargers(map); redrawServices(map); redrawTraffic(map) })
    map.on('dragstart', () => clearTimeout(alone))
    // `by` is the number of the app's own move (go below), 0 for the user's hand
    map.on('zoom', () => zoomMarks(map))
    lookMarks(map, look)
    zoomMarks(map)
    map.on('move', e => tell({ view: place(), by: e.by || 0 }))
    map.on('moveend', e => tell({ view: place(), by: e.by || 0, still: true }))
    map.on('error', e => tell({ error: String(e.error && e.error.message || 'unknown') }))
    map.on('sourcedata', e => { if (e.tile && e.tile.state === 'loaded') tell({ tiles: true }) })
    map.once('idle', () => tell({ drawn: true }))
}

export const maps = {
    // The window's look, font and language, and where to be: { lng, lat, zoom }
    start(given, view) {
        look = given
        try { open(view) } catch (e) { tell({ broken: String(e && e.message || e).replace(/^WebGL2 is required[^]*/, 'The map needs WebGL2, which your graphics driver doesn\'t support.') }) }
    },
    restyle(given) {
        look = given
        if (map) { map.setStyle(style(look, look.font, look.lang)); drawPills(map, look); drawServices(map, look); drawTraffic(map, look); redrawCounts(map, look); lookMarks(map, look) }
        drawPin(pinned)
        drawEnds(map, ends, look)
    },
    // The picked place's pin, { lng, lat }, or null: also when it has a mark, which then is highlighted (picked, charger)
    pin(at) {
        pinned = at
        drawPin(at)
    },
    // The favourites: [{ key, name, glyph, lng, lat }]
    marks(given) {
        marks = given
        drawMarks(map, marks)
    },
    // The key of the picked one, or ""
    picked(key) { pickMark(map, key) },
    // The ways from one place to another: { lines: [[[lng, lat] …] …], index (the one picked) }, or null
    route(given) { setRoute(map, given) },
    // Its places as marks.js's drawEnds takes them, or null
    ends(given) {
        ends = given
        drawEnds(map, ends, look)
    },
    // The charging points: [[lng, lat, kW, 'free' | 'taken' | 'broken' | 'unknown', free, how many] …], or null for none
    chargers(given) { setChargers(map, given) },
    // The picked one, as one of them, or null
    charger(given) { setCharger(map, given); clearPill(map, given) },
    // The services searched for, and the picked one of them, as services.js takes them, or null
    services(given) { setServices(map, given, look) },
    service(given) { setService(map, given) },
    // The disturbances of the traffic, and the picked one of them, as traffic.js takes them, or null
    traffic(given) { setTraffic(map, given, look) },
    incident(given) { setIncident(map, given) },
    // Where this computer is (here.js), or null. At a Place, its dot is that one's mark: picked too
    here(given) { setHere(map, given); pickMark(map) },
    // Gone, with its graphics memory: the view it was in has closed, and start() makes another
    end() {
        clearTimeout(alone)
        if (!map) return
        drawMarks(null, [])
        drawEnds(null)
        map.remove()
        map = pin = pinned = ends = last = null
        marks = []
    },
    // The same picture once more (WebMap.qml, as the window goes out of sight)
    again() { if (map) map.triggerRepaint() },
    // The step of it looked at, { lng, lat }, or null
    step(at) { setStep(map, at) },
    // To a view: at once (ms 0), eased, or flown to when it is far
    go(view, ms, by) {
        if (!map) return
        const to = { center: [view.lng, view.lat], zoom: view.zoom }
        if (!ms) map.jumpTo(to, { by })
        else if (ms > 600) map.flyTo({ ...to, duration: ms }, { by })       // not maxDuration: a longer flight would jump
        else map.easeTo({ ...to, duration: ms, easing: t => 1 - (1 - t) ** 3 }, { by })
    }
}

// Before anything else: the element the map goes in, who hears what it tells, where MapLibre's worker is, and more of
// MapLibre's options (how Companion's fetches its tiles)
export function begin(el, hear, worker, options = {}) {
    box = el
    tell = hear
    more = options
    maplibregl.setWorkerUrl(worker)
}
export const { addProtocol } = maplibregl
