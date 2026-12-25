// The window's page: WebMap.qml calls `maps`, and what the map tells goes out as a line on the console ("@maps " and JSON),
// which WebMap.qml reads. No web channel: that would be one more package for a handful of words.
import { begin, maps } from './map.js'

const tell = said => console.log('@maps ' + JSON.stringify(said))
window.maps = maps

// The window's keys stay with the window (MapView.qml takes the focus back after a click), and the page losing it isn't
// the end of a drag, as MapLibre takes it to be
window.addEventListener('blur', e => e.stopImmediatePropagation(), true)

// A module's worker can't be read from a file: address by its own, but one from a blob: can
const worker = await (await fetch('./vendor/maplibre-gl-worker.mjs')).blob()
begin(document.getElementById('map'), tell, URL.createObjectURL(new Blob([worker], { type: 'text/javascript' })))
tell({ ready: true })
