// The map's page: what WebMap.qml asks of it is `maps` below, and what it tells goes out as a line on the console
// ("@maps " and JSON), which WebMap.qml reads. No web channel: that would be one more package for a handful of words.
import * as maplibregl from './vendor/maplibre-gl.mjs'
import { style } from './style.js'

const tell = said => console.log('@maps ' + JSON.stringify(said))
let map = null, look = null

const place = () => {
    const c = map.getCenter()
    return { lng: c.lng, lat: c.lat, zoom: map.getZoom() }
}

// A double click zooms in where it is (⇧: out). Told from two clicks here, not by the page's dblclick: whether
// QtWebEngine counts two clicks as one depends on the events' own times
let last = null
function twice(e) {
    const now = performance.now(), { x, y } = e.point
    const second = last && now - last.at < 400 && Math.hypot(x - last.x, y - last.y) < 8
    last = second ? null : { at: now, x, y }
    if (second) map.easeTo({ zoom: map.getZoom() + (e.originalEvent.shiftKey ? -1 : 1), around: e.lngLat, duration: 300 })
}

function open(view) {
    map = new maplibregl.Map({
        container: 'map', style: style(look, look.font, look.lang), center: [view.lng, view.lat], zoom: view.zoom,
        minZoom: 1.5, maxZoom: 20, attributionControl: false, keyboard: false, fadeDuration: 150,
        doubleClickZoom: false,         // twice() above
        // North stays up: nothing here turns it back yet
        dragRotate: false, pitchWithRotate: false, touchPitch: false
    })
    map.touchZoomRotate.disableRotation()
    map.scrollZoom.setWheelZoomRate(1 / 200)        // a mouse's notch: a fifth of a zoom level, not a tenth
    map.on('click', twice)
    // `by` is the number of the app's own move (go below), 0 for the user's hand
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
        if (map) map.setStyle(style(look, look.font, look.lang))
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
