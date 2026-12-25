// The charging points on the map (lib/chargers.py): a part of its style (style.js), over the names, so a new style (light, dark)
// has them from the start. Near, a site is a pill with its power in kW; far out they gather into a ring with how many sites
// it holds. Free, none free and not known are told by the pill's form too, not by its colour alone: a filled one with a bolt,
// an outlined one with a cross, a dashed one with a question mark.
let sites = []

const data = () => ({ type: 'FeatureCollection', features: sites.map(([lng, lat, kw, state]) => (
    { type: 'Feature', properties: { kw, state, lng, lat }, geometry: { type: 'Point', coordinates: [lng, lat] } })) })

export const SITE = 'charger', GROUP = 'charger-group'
export const chargerSource = () => ({ type: 'geojson', data: data(), cluster: true, clusterMaxZoom: 13, clusterRadius: 46 })

const inks = look => ({ ground: look.light ? '#ffffff' : look.ground, text: look.light ? '#2b2630' : look.text, go: look.light ? look.goDark : look.go })

export function chargerLayers(look, font) {
    const { ground, text, go } = inks(look), bold = [font + ' Bold'], single = ['!', ['has', 'point_count']]
    return [
        { id: GROUP, type: 'circle', source: 'chargers', filter: ['has', 'point_count'],
          paint: { 'circle-radius': ['step', ['get', 'point_count'], 13, 10, 15, 100, 18, 1000, 22], 'circle-color': ground,
                   'circle-stroke-color': go, 'circle-stroke-width': 2.5 } },
        { id: 'charger-count', type: 'symbol', source: 'chargers', filter: ['has', 'point_count'],
          layout: { 'text-field': ['to-string', ['get', 'point_count']], 'text-font': bold, 'text-size': 12, 'text-allow-overlap': true, 'text-ignore-placement': true },
          paint: { 'text-color': text } },
        { id: SITE, type: 'symbol', source: 'chargers', filter: single,
          layout: { 'icon-image': ['concat', 'charger-', ['get', 'state']], 'icon-text-fit': 'width', 'icon-allow-overlap': true, 'text-allow-overlap': true,
                    'text-field': ['to-string', ['get', 'kw']], 'text-font': bold, 'text-size': 12, 'symbol-sort-key': ['get', 'kw'], 'symbol-z-order': 'source' },
          paint: { 'text-color': ['match', ['get', 'state'], 'free', ground, text] } }
    ]
}

// The pills, drawn here in the look's colours; the part under the number stretches to its width
const SCALE = 3, WIDE = 40, HIGH = 22
function pill(state, look) {
    const { ground, text, go } = inks(look), edge = state === 'free' ? ground : state === 'none' ? look.stop : text
    const canvas = document.createElement('canvas')
    canvas.width = WIDE * SCALE; canvas.height = HIGH * SCALE
    const g = canvas.getContext('2d')
    g.scale(SCALE, SCALE)
    g.beginPath(); g.roundRect(1.25, 1.25, WIDE - 2.5, HIGH - 2.5, 7)
    g.fillStyle = state === 'free' ? go : ground; g.fill()
    if (state === 'unknown') g.setLineDash([3, 2.4])
    g.lineWidth = state === 'free' ? 1.5 : 2; g.strokeStyle = edge; g.stroke()
    g.setLineDash([])
    g.fillStyle = g.strokeStyle = state === 'free' ? ground : edge
    g.lineCap = 'round'; g.lineWidth = 2
    if (state === 'free') g.fill(new Path2D('M12.2 4.6 6.6 12h3.6l-1 5.4L14.8 10h-3.6z'))
    else if (state === 'none') g.stroke(new Path2D('M7.4 8 13.4 14M13.4 8 7.4 14'))
    else { g.font = `700 13px "${look.font}", sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('?', 10.6, HIGH / 2 + 0.5) }
    return g.getImageData(0, 0, canvas.width, canvas.height)
}
// In a style from its start, and again in a new look's colours (map.js). Not only when the map misses one: those it then
// draws without a pill stay so
export function drawPills(map, look) {
    const px = n => n * SCALE
    for (const state of ['free', 'none', 'unknown']) {
        const id = 'charger-' + state, image = pill(state, look)
        if (map.hasImage(id)) map.updateImage(id, image)
        else map.addImage(id, image, { pixelRatio: SCALE, stretchX: [[px(20), px(32)]], content: [px(18), px(3), px(34), px(19)] })
    }
}

export function setChargers(map, given) {
    sites = given || []
    map?.getSource('chargers')?.setData(data())
}
// What a click says when a charging point is under it: its place, or a group's, gone nearer to until it opens
export function chargerAt(map, { x, y }) {
    const layers = [SITE, GROUP].filter(id => map.getLayer(id))
    const f = layers.length && map.queryRenderedFeatures([[x - 4, y - 4], [x + 4, y + 4]], { layers })[0]
    if (!f) return null
    if (f.layer.id === SITE) return { lng: f.properties.lng, lat: f.properties.lat }
    map.getSource('chargers').getClusterExpansionZoom(f.properties.cluster_id).then(
        zoom => map.easeTo({ center: f.geometry.coordinates, zoom: Math.min(zoom + 0.2, 16), duration: 500 }), () => {})
    return { group: true }
}
