// Where this computer is: a dot over the map, and a circle as wide as it is sure of, a part of the map's style as the route is
// (route.js). An answer sure only to kilometres has the circle alone, dashed: a dot in its middle would say too much. One
// known by a Place's Wi-Fi has the dot with the Place's name, in its mark's stead.
import * as maplibregl from './vendor/maplibre-gl.mjs'

const BLUE = '#2f7de1'      // every map's colour for it, apart from the favourites' and the route's, the theme's own
let at = null, dot = null

// A circle on the ground: its corners, metres from the middle
function ring({ lng, lat, accuracy }) {
    const up = accuracy / 111320, side = up / Math.max(0.01, Math.cos(lat * Math.PI / 180))
    return Array.from({ length: 73 }, (_, i) => [lng + side * Math.sin(i * Math.PI / 36), lat + up * Math.cos(i * Math.PI / 36)])
}
const data = () => ({ type: 'FeatureCollection', features: !at || at.name ? []
    : [{ type: 'Feature', properties: { rough: !!at.rough }, geometry: { type: 'Polygon', coordinates: [ring(at)] } }] })

export const hereSource = () => ({ type: 'geojson', data: data() })
export const hereLayers = () => [
    { id: 'here', type: 'fill', source: 'here', paint: { 'fill-color': BLUE, 'fill-opacity': ['case', ['get', 'rough'], 0.08, 0.16] } },
    { id: 'here-edge', type: 'line', source: 'here', filter: ['!', ['get', 'rough']], paint: { 'line-color': BLUE, 'line-width': 1.5, 'line-opacity': 0.7 } },
    { id: 'here-rough', type: 'line', source: 'here', filter: ['get', 'rough'], paint: { 'line-color': BLUE, 'line-width': 2, 'line-dasharray': [3, 3] } }
]
export const redrawHere = map => map?.getSource('here')?.setData(data())

// { lng, lat, accuracy, rough, name, key }: name the Place's, "" for none, and key its mark's; or null
export function setHere(map, given) {
    at = given
    if (dot) dot.remove()
    dot = null
    redrawHere(map)
    if (!map || !at || at.rough) return
    const el = document.createElement('div')
    el.className = 'here'
    el.append(document.createElement('i'))
    if (at.name) {
        const name = document.createElement('b')
        name.textContent = at.name
        el.append(name)
    }
    // A click on it is one on the Place's mark
    if (at.key) { el.classList.add('mark'); el.dataset.key = at.key }
    dot = new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat([at.lng, at.lat]).addTo(map)
}
