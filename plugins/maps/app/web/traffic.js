// Disturbances of the traffic (lib/traffic.py's shape): the stretch of road each is on, and at it a diamond with the kind's icon, in
// the kind's colour. A diamond, as the rest of the map's marks are discs and pills. Where one has no room it is a small diamond. What
// the kinds are comes with them, so nothing here knows any, nor whose they are. Those by which a road is cut or that are dangers show from
// afar, the others once near; those on the open route always do. The picked one is over the others with a ring round it.
import { inks, putImage } from './gather.js'
import { drawn, family, inked } from './ink.js'

let kinds = {}, marks = [], picked = null

const feature = (type, coordinates, properties) => ({ type: 'Feature', properties, geometry: { type, coordinates } })
const props = ({ id, kind, always }) => ({ id, kind, order: Object.keys(kinds).indexOf(kind), far: !!always || (kinds[kind] || {}).tone === 'danger' })
const points = list => ({ type: 'FeatureCollection', features: list.map(m => feature('Point', m.at, props(m))) })
const roads = list => ({ type: 'FeatureCollection', features: list.filter(m => m.lines.length).map(m => feature('MultiLineString', m.lines, props(m))) })

const MARK = 'traffic', DOT = 'traffic-dot', ROAD = 'traffic-road', PICKED = 'traffic-picked', NEAR = 7
export const trafficSources = () => ({
    traffic: { type: 'geojson', data: points(marks) }, 'traffic-roads': { type: 'geojson', data: roads(marks) },
    incident: { type: 'geojson', data: points(picked ? [picked] : []) }, 'incident-roads': { type: 'geojson', data: roads(picked ? [picked] : []) } })

// The kinds' own colours. Yellow bright enough for a dark map is too faint on a light one
const tones = look => ({ danger: inks(look).stop, warning: look.light ? look.warnDark : look.warn, quiet: inks(look).faint })
const toneOf = (kind, look) => tones(look)[(kinds[kind] || {}).tone] || tones(look).quiet
const colours = look => Object.keys(kinds).length ? ['match', ['get', 'kind'], ...Object.keys(kinds).flatMap(k => [k, toneOf(k, look)]), tones(look).quiet] : tones(look).quiet

const seen = ['any', ['get', 'far'], ['>=', ['zoom'], NEAR]]
// Under the names, over the route, whose colour stays on both sides of it
export function trafficRoads(look) {
    const width = more => ['interpolate', ['linear'], ['zoom'], 5, 2 + more, 12, 3 + more, 17, 6 + more]
    const line = (id, source, colour, more) => ({ id, type: 'line', source, filter: seen, layout: { 'line-cap': 'round', 'line-join': 'round' },
                                                  paint: { 'line-color': colour, 'line-width': width(more) } })
    const { ground } = inks(look)
    return [line(ROAD + '-edge', 'traffic-roads', ground, 2), line(ROAD, 'traffic-roads', colours(look), 0),
            line('incident-road-edge', 'incident-roads', ground, 5), line('incident-road', 'incident-roads', colours(look), 2.5)]
}
export function trafficLayers() {
    const mark = (id, source, layout) => ({ id, type: 'symbol', source, filter: seen,
        layout: { 'icon-image': ['concat', id + '-', ['get', 'kind']], 'icon-padding': 0, 'symbol-sort-key': ['get', 'order'], ...layout } })
    const over = { 'icon-allow-overlap': true }
    return [mark(DOT, 'traffic', { ...over, 'icon-ignore-placement': true }), mark(MARK, 'traffic', {}), { ...mark(PICKED, 'incident', over), filter: true }]
}

const SIDE = 20, SMALL = 8          // a diamond's side
function diamond(kind, look, side, ring) {
    const box = Math.ceil((side + 2 * ring) * Math.SQRT2 / 2) * 2, { ground } = inks(look)
    return drawn(box, box, g => {
        const put = (out, colour) => {
            const a = side + 2 * out
            g.save(); g.translate(box / 2, box / 2); g.rotate(Math.PI / 4)
            g.beginPath(); g.roundRect(-a / 2, -a / 2, a, a, Math.max(1.5, a / 5)); g.fillStyle = colour; g.fill(); g.restore()
        }
        if (ring) { put(ring, look.primary); put(ring - 2.5, ground) }
        put(0, ground); put(side > SMALL ? -1.5 : -1.25, toneOf(kind, look))
        if (side <= SMALL) return
        g.fillStyle = ground
        inked(g, kinds[kind].glyph, { size: 13, family: family(look.icons) }, box / 2, box / 2)
    })
}
// In a style from its start, and again for another look (as chargers.js's pills)
export function drawTraffic(map, look) {
    for (const kind of Object.keys(kinds)) {
        putImage(map, `${MARK}-${kind}`, diamond(kind, look, SIDE, 0))
        putImage(map, `${DOT}-${kind}`, diamond(kind, look, SMALL, 0))
        putImage(map, `${PICKED}-${kind}`, diamond(kind, look, SIDE + 2, 4))
    }
    // The style may have been made before the kinds were known
    for (const id of [ROAD, 'incident-road']) if (map.getLayer(id)) map.setPaintProperty(id, 'line-color', colours(look))
}

function redrawPicked(map) {
    map?.getSource('incident')?.setData(points(picked ? [picked] : []))
    map?.getSource('incident-roads')?.setData(roads(picked ? [picked] : []))
}
export function redrawTraffic(map) {
    map?.getSource('traffic')?.setData(points(marks))
    map?.getSource('traffic-roads')?.setData(roads(marks))
    redrawPicked(map)
}
// { kinds: { id: { glyph (the icon's character), tone } }, marks: [{ id, kind, at: [lng, lat], lines, always }] }, or null
export function setTraffic(map, given, look) {
    marks = given ? given.marks : []
    if (given && JSON.stringify(given.kinds) !== JSON.stringify(kinds)) {
        kinds = given.kinds
        if (map) drawTraffic(map, look)
    }
    redrawTraffic(map)
}
// The picked one, as one of the marks, or null
export function setIncident(map, given) { picked = given; redrawPicked(map) }
// The one under a click, { id, road }: its sign's first, else its road's, which may be long
export function trafficAt(map, { x, y }) {
    const under = (ids, by) => { const layers = ids.filter(id => map.getLayer(id)); return layers.length && map.queryRenderedFeatures([[x - by, y - by], [x + by, y + by]], { layers })[0] }
    const sign = under([PICKED, MARK, DOT], 3), f = sign || under(['incident-road', ROAD], 4)
    return f ? { id: f.properties.id, road: !sign } : null
}
