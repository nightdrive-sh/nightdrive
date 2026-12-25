// The charging points on the map (lib/chargers.py): a part of its style (style.js), over the names, so a new style (light, dark)
// has them from the start. Near, a site is a pill: its power, always with its unit ("22" alone read as 22 chargers), and
// under it the free ones of all. Where two lines have no room it is the power alone, and where not even that has, a dot. Far
// out they gather into a ring with how many sites it holds. Free, none free and not known are told by the pill's form too,
// not by its colour alone: a filled one with a bolt, an outlined one with a cross, a dashed one with a question mark.
let sites = []

const data = () => ({ type: 'FeatureCollection', features: sites.map(([lng, lat, kw, state, free, total]) => (
    { type: 'Feature', properties: { kw, state, lng, lat, count: (state === 'unknown' ? '?' : free) + '/' + total }, geometry: { type: 'Point', coordinates: [lng, lat] } })) })

const SITE = 'charger', SHORT = 'charger-short', DOT = 'charger-dot', GROUP = 'charger-group'
export const chargerSource = () => ({ type: 'geojson', data: data(), cluster: true, clusterMaxZoom: 13, clusterRadius: 46 })

const STATES = ['free', 'none', 'unknown']
const inks = look => ({ ground: look.light ? '#ffffff' : look.ground, text: look.light ? '#2b2630' : look.text, go: look.light ? look.goDark : look.go })

export function chargerLayers(look, font) {
    const { ground, text, go } = inks(look), bold = [font + ' Bold'], single = ['!', ['has', 'point_count']], state = ['get', 'state']
    const strong = { 'text-font': ['literal', bold] }, quiet = { 'text-font': ['literal', [font + ' Medium']], 'font-scale': 0.8 }
    const sign = ['image', ['concat', 'charger-sign-', state]], power = [['to-string', ['get', 'kw']], strong, ' kW', quiet], count = [['get', 'count'], { ...strong, 'font-scale': 0.85 }]
    // Neither lies over another. A layer later in the list gets its room first, so a site's short pill comes only where its
    // whole one didn't: that one lies over it. The most powerful first
    const pill = (id, field) => ({ id, type: 'symbol', source: 'chargers', filter: single,
        layout: { 'icon-image': ['concat', 'charger-', state], 'icon-text-fit': 'both', 'text-field': field, 'text-font': bold, 'text-size': 13,
                  'text-line-height': 1.1, 'text-max-width': 100, 'text-padding': 1, 'icon-padding': 1, 'symbol-sort-key': ['-', ['get', 'kw']] },
        paint: { 'text-color': ['match', state, 'free', ground, text] } })
    return [
        { id: DOT, type: 'circle', source: 'chargers', filter: single,
          paint: { 'circle-radius': 4, 'circle-color': ['match', state, 'free', go, ground], 'circle-stroke-width': 2,
                   'circle-stroke-color': ['match', state, 'free', ground, 'none', look.stop, text] } },
        { id: GROUP, type: 'circle', source: 'chargers', filter: ['has', 'point_count'],
          paint: { 'circle-radius': ['step', ['get', 'point_count'], 13, 10, 15, 100, 18, 1000, 22], 'circle-color': ground,
                   'circle-stroke-color': go, 'circle-stroke-width': 2.5 } },
        pill(SHORT, ['format', sign, {}, ' ', {}, ...power]),
        // Not known: "?/4" says it, a sign before it would be a second question mark
        pill(SITE, ['case', ['==', state, 'unknown'], ['format', ...power, '\n', {}, ...count], ['format', ...power, '\n', {}, sign, {}, ' ', {}, ...count]]),
        // Its padding is the ring's, so no pill lies over one
        { id: 'charger-count', type: 'symbol', source: 'chargers', filter: ['has', 'point_count'],
          layout: { 'text-field': ['to-string', ['get', 'point_count']], 'text-font': bold, 'text-size': 12, 'text-allow-overlap': true, 'text-padding': 9 },
          paint: { 'text-color': text } }
    ]
}

// The pills and their signs, drawn here in the look's colours; a pill's middle stretches to its text's size
const SCALE = 3, WIDE = 40, HIGH = 24, SIGN = 10
function drawn(wide, high, draw) {
    const canvas = document.createElement('canvas')
    canvas.width = wide * SCALE; canvas.height = high * SCALE
    const g = canvas.getContext('2d')
    g.scale(SCALE, SCALE)
    draw(g)
    return g.getImageData(0, 0, canvas.width, canvas.height)
}
const pill = (state, look) => drawn(WIDE, HIGH, g => {
    const { ground, text, go } = inks(look)
    g.beginPath(); g.roundRect(1.25, 1.25, WIDE - 2.5, HIGH - 2.5, 7)
    g.fillStyle = state === 'free' ? go : ground; g.fill()
    if (state === 'unknown') g.setLineDash([3, 2.4])
    g.lineWidth = state === 'free' ? 1.5 : 2; g.strokeStyle = state === 'free' ? ground : state === 'none' ? look.stop : text; g.stroke()
})
const sign = (state, look) => drawn(SIGN, SIGN, g => {
    const { ground, text } = inks(look)
    g.fillStyle = g.strokeStyle = state === 'free' ? ground : state === 'none' ? look.stop : text
    g.lineCap = 'round'; g.lineWidth = 2
    if (state === 'free') g.fill(new Path2D('M6.4 0 1.4 5.8h3L3.6 10 8.6 4.2H5.4z'))
    else if (state === 'none') g.stroke(new Path2D('M2 2 8 8M8 2 2 8'))
    else { g.font = `700 11px "${look.font}", sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('?', SIGN / 2, SIGN / 2 + 0.5) }
})
// In a style from its start, and again in a new look's colours (map.js). Not only when the map misses one: those it then
// draws without a pill stay so
export function drawPills(map, look) {
    const px = n => n * SCALE
    const put = (id, image, more) => map.hasImage(id) ? map.updateImage(id, image) : map.addImage(id, image, { pixelRatio: SCALE, ...more })
    for (const state of STATES) {
        put('charger-' + state, pill(state, look), { stretchX: [[px(10), px(30)]], stretchY: [[px(10), px(14)]], content: [px(6), px(3), px(34), px(21)] })
        put('charger-sign-' + state, sign(state, look))
    }
}

export function setChargers(map, given) {
    sites = given || []
    map?.getSource('chargers')?.setData(data())
}
// What a click says when a charging point is under it: its place, or a group's, gone nearer to until it opens
export function chargerAt(map, { x, y }) {
    const layers = [SITE, SHORT, DOT, GROUP].filter(id => map.getLayer(id))
    const f = layers.length && map.queryRenderedFeatures([[x - 4, y - 4], [x + 4, y + 4]], { layers })[0]
    if (!f) return null
    if (f.layer.id !== GROUP) return { lng: f.properties.lng, lat: f.properties.lat }
    map.getSource('chargers').getClusterExpansionZoom(f.properties.cluster_id).then(
        zoom => map.easeTo({ center: f.geometry.coordinates, zoom: Math.min(zoom + 0.2, 16), duration: 500 }), () => {})
    return { group: true }
}
