// The way from one place to another on the map: a part of its style (style.js), under the names, so a new style (light, dark)
// has it from the start. The one picked in the desk's colour over the others, which a click picks (map.js); a step of it is a dot.
let lines = [], index = 0, step = null

const feature = (kind, type, coordinates, more = {}) => ({ type: 'Feature', properties: { kind, ...more }, geometry: { type, coordinates } })
const data = () => ({ type: 'FeatureCollection', features: [
    ...lines.map((line, i) => feature(i === index ? 'way' : 'other', 'LineString', line, { i })),
    ...(step ? [feature('step', 'Point', [step.lng, step.lat])] : [])
] })

export const OTHER = 'route-other'
export const routeSource = () => ({ type: 'geojson', data: data() })
export function routeLayers(look, p) {
    const width = more => ['interpolate', ['linear'], ['zoom'], 5, 3 + more, 12, 5 + more, 17, 9 + more]
    const line = (id, kind, colour, more, opacity = 1) => ({
        id, type: 'line', source: 'route', filter: ['==', ['get', 'kind'], kind],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': colour, 'line-width': width(more), 'line-opacity': opacity } })
    const edge = look.light ? '#ffffff' : look.ground
    return [
        line('route-other-edge', 'other', edge, 3), line(OTHER, 'other', p.quiet, 0, 0.6),
        line('route-edge', 'way', edge, 4), line('route', 'way', look.primary, 0),
        { id: 'route-step', type: 'circle', source: 'route', filter: ['==', ['get', 'kind'], 'step'],
          paint: { 'circle-radius': 7, 'circle-color': edge, 'circle-stroke-width': 4, 'circle-stroke-color': look.light ? '#2b2630' : look.text } }
    ]
}

// Also once a style has loaded (map.js): until then it has no source, and what came meanwhile would be missing
export const redraw = map => map?.getSource('route')?.setData(data())
export function setRoute(map, given) {
    lines = given ? given.lines : []
    index = given ? given.index : 0
    redraw(map)
}
export function setStep(map, at) { step = at; redraw(map) }
