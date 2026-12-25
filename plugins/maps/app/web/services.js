// The services searched for in an area (lib/services.py): a disc each with the kind's icon, and its name where it has room.
// Those known to be closed now are faint, and say so. Where two have no room one is a dot; further out they gather. The
// picked one is over them all with a ring round it, as a favourite is.
import { drawn, groupCount, groupRing, inks, openGroup, putImage } from './gather.js'

let glyph = '', places = [], picked = null

const points = list => ({ type: 'FeatureCollection', features: list.map(([lng, lat, state, name, id], i) => (
    { type: 'Feature', properties: { state, name, id, i }, geometry: { type: 'Point', coordinates: [lng, lat] } })) })

// Not 'service': that is a kind of road in the style
const MARK = 'found', DOT = 'found-dot', GROUP = 'found-group', PICKED = 'found-picked'
export const serviceSources = () => ({ services: { type: 'geojson', data: points(places), cluster: true, clusterMaxZoom: 14, clusterRadius: 34 },
                                       service: { type: 'geojson', data: points(picked ? [picked] : []) } })

export function serviceLayers(look, font) {
    const { ground, text } = inks(look), single = ['!', ['has', 'point_count']], closed = ['==', ['get', 'state'], 'closed']
    const mark = (id, source, filter, faint) => ({ id, type: 'symbol', source, filter,
        layout: { 'icon-image': id, 'icon-padding': 1, 'text-field': ['case', closed, ['format', ['get', 'name'], {}, '\nClosed', { 'font-scale': 0.85 }], ['get', 'name']],
                  'text-font': [font + ' Bold'], 'text-size': 11.5, 'text-anchor': 'top', 'text-offset': [0, 1.25], 'text-max-width': 9, 'text-optional': true,
                  'symbol-sort-key': ['get', 'i'] },      // the nearest first
        paint: { 'text-color': text, 'text-halo-color': ground, 'text-halo-width': 1.5, 'icon-opacity': ['case', closed, faint, 1], 'text-opacity': ['case', closed, Math.min(1, faint + 0.15), 1] } })
    const one = mark(PICKED, 'service', true, 1)
    return [
        { id: DOT, type: 'circle', source: 'services', filter: single,
          paint: { 'circle-radius': 4, 'circle-color': look.primary, 'circle-stroke-width': 1.5, 'circle-stroke-color': ground, 'circle-opacity': ['case', closed, 0.5, 1] } },
        groupRing(GROUP, 'services', look, look.primary),
        mark(MARK, 'services', single, 0.5),
        groupCount('found-count', 'services', look, font),
        { ...one, layout: { ...one.layout, 'icon-allow-overlap': true, 'text-allow-overlap': true, 'text-offset': [0, 1.6] } }
    ]
}

const DISC = 26, RING = 4
const disc = (look, ring) => drawn(DISC + 2 * ring, DISC + 2 * ring, g => {
    const { ground } = inks(look), middle = DISC / 2 + ring
    const round = (r, colour) => { g.beginPath(); g.arc(middle, middle, r, 0, 2 * Math.PI); g.fillStyle = colour; g.fill() }
    if (ring) { round(DISC / 2 + ring, look.primary); round(DISC / 2 + ring - 2.5, ground) }
    // The favourites' disc the other way round: theirs is filled with the theme's colour
    round(DISC / 2, look.primary)
    round(DISC / 2 - 2, ground)
    g.fillStyle = look.light ? look.primary : inks(look).text
    g.font = `15px "${look.icons.replace(/["\\]/g, '')}"`
    g.textAlign = 'center'; g.textBaseline = 'middle'
    g.fillText(glyph, middle, middle + 0.5)
})
// In a style from its start, and again for another look or kind (as chargers.js's pills)
export function drawServices(map, look) {
    putImage(map, MARK, disc(look, 0))
    putImage(map, PICKED, disc(look, RING))
}

export function redrawServices(map) {
    map?.getSource('services')?.setData(points(places))
    map?.getSource('service')?.setData(points(picked ? [picked] : []))
}
// { glyph, marks: [[lng, lat, 'open' | 'closed' | 'unknown', name, id] …] }, or null
export function setServices(map, given, look) {
    places = given ? given.marks : []
    if (given && given.glyph !== glyph) {
        glyph = given.glyph
        if (map) drawServices(map, look)
    }
    redrawServices(map)
}
export function setService(map, given) { picked = given; redrawServices(map) }
// The one under a click, { id }, or { group } gone nearer to
export function serviceAt(map, { x, y }) {
    const layers = [PICKED, MARK, DOT, GROUP].filter(id => map.getLayer(id))
    const f = layers.length && map.queryRenderedFeatures([[x - 4, y - 4], [x + 4, y + 4]], { layers })[0]
    return !f ? null : f.layer.id === GROUP ? openGroup(map, f) : { id: f.properties.id }
}
