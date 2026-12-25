// The map's page: what WebMap.qml asks of it is `maps` below, and what it tells goes out as a line on the console
// ("@maps " and JSON), which WebMap.qml reads. No web channel: that would be one more package for a handful of words.
import * as maplibregl from './vendor/maplibre-gl.mjs'
import { style } from './style.js'
import { drawMarks, lookMarks, markOf, zoomMarks } from './marks.js'

const tell = said => console.log('@maps ' + JSON.stringify(said))
let map = null, look = null, pinned = null, marks = []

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
const NAMED = ['poi-dot', 'poi', 'station']
function asked({ x, y }, at, mark) {
    if (mark) return tell({ mark })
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
    pin = null
    if (!map || !at) return
    const el = document.createElement('div'), edge = look.light ? '#ffffff' : look.ground
    el.innerHTML = `<svg style="display:block" width="30" height="38" viewBox="0 0 30 38"><path d="M15 36.5C9 28 2.5 22 2.5 14.5a12.5 12.5 0 0 1 25 0C27.5 22 21 28 15 36.5Z"
        fill="${look.primary}" stroke="${edge}" stroke-width="2"/><circle cx="15" cy="14.5" r="4.5" fill="${edge}"/></svg>`
    pin = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([at.lng, at.lat]).addTo(map)
}

function open(view) {
    map = new maplibregl.Map({
        container: 'map', style: style(look, look.font, look.lang), center: [view.lng, view.lat], zoom: view.zoom,
        minZoom: 1.5, maxZoom: 20, attributionControl: false, keyboard: false, fadeDuration: 150,
        doubleClickZoom: false,         // clicked() above
        // North stays up: nothing here turns it back yet
        dragRotate: false, pitchWithRotate: false, touchPitch: false
    })
    map.touchZoomRotate.disableRotation()
    map.scrollZoom.setWheelZoomRate(1 / 200)        // a mouse's notch: a fifth of a zoom level, not a tenth
    map.on('click', clicked)
    map.on('contextmenu', e => { clearTimeout(alone); asked(e.point, e.lngLat, markOf(e.originalEvent.target)) })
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

window.maps = {
    // The window's look, font and language, and where to be: { lng, lat, zoom }
    start(given, view) {
        look = given
        try { open(view) } catch (e) { tell({ broken: String(e && e.message || e).replace(/^WebGL2 is required[^]*/, 'It needs WebGL2, which the graphics driver here does not give.') }) }
    },
    restyle(given) {
        look = given
        if (map) { map.setStyle(style(look, look.font, look.lang)); lookMarks(map, look) }
        drawPin(pinned)
    },
    // The picked place's pin, { lng, lat }, or null
    pin(at) {
        pinned = at
        drawPin(at)
    },
    // The favourites: [{ key, name, glyph, lng, lat }]
    marks(given) {
        marks = given
        drawMarks(map, marks)
    },
    // To a view: at once (ms 0), eased, or flown to when it is far
    go(view, ms, by) {
        if (!map) return
        const to = { center: [view.lng, view.lat], zoom: view.zoom }
        if (!ms) map.jumpTo(to, { by })
        else if (ms > 600) map.flyTo({ ...to, duration: ms }, { by })       // not maxDuration: a longer flight would jump
        else map.easeTo({ ...to, duration: ms, easing: t => 1 - (1 - t) ** 3 }, { by })
    }
}

// The window's keys stay with the window (MapView.qml takes the focus back after a click), and the page losing it isn't
// the end of a drag, as MapLibre takes it to be
window.addEventListener('blur', e => e.stopImmediatePropagation(), true)

// A module's worker can't be read from a file: address by its own, but one from a blob: can
const worker = await (await fetch('./vendor/maplibre-gl-worker.mjs')).blob()
maplibregl.setWorkerUrl(URL.createObjectURL(new Blob([worker], { type: 'text/javascript' })))
tell({ ready: true })
