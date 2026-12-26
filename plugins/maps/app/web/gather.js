// What the layers of many marks share (chargers.js, services.js): marks close together gather into a ring with how many it
// holds, which a click opens by going nearer; and images of their own (ink.js), as the style has none.
import { drawn, family, inked, SCALE } from './ink.js'

export const inks = look => ({ ground: look.light ? '#ffffff' : look.ground, text: look.light ? '#2b2630' : look.text, go: look.light ? look.goDark : look.go,
    stop: look.light ? look.stopDark : look.stop, faint: look.light ? '#77707c' : look.faint })

// The ring and its number: two layers, as other marks may come between them. `ring` is its colour
export const groupRing = (id, source, look, ring) => ({ id, type: 'circle', source, filter: ['has', 'point_count'],
    paint: { 'circle-radius': ['step', ['get', 'point_count'], 13, 10, 15, 100, 18, 1000, 22], 'circle-color': inks(look).ground,
             'circle-stroke-color': ring, 'circle-stroke-width': 2.5 } })
// Its padding is the ring's, so no mark lies over one
const COUNT = 'count-'
export const groupCount = (id, source) => ({ id, type: 'symbol', source, filter: ['has', 'point_count'],
    layout: { 'icon-image': ['concat', COUNT, ['get', 'point_count']], 'icon-allow-overlap': true, 'icon-padding': 8 } })

// The numbers are images, as MapLibre puts text by the font's line and not in the ring's middle. Which there will be only the
// map knows, once it has gathered: each is drawn as it is asked for, and all again in a new look
const counts = new Set()
function drawCount(map, look, id) {
    const text = id.slice(COUNT.length), wide = 6 + 8 * text.length
    putImage(map, id, drawn(wide, 16, g => {
        g.fillStyle = inks(look).text
        inked(g, text, { weight: 700, size: 12, family: family(look.font) + ', sans-serif' }, wide / 2, 8)
    }))
}
// `look` is asked each time, as it changes
export const answerCounts = (map, look) => map.setMissingStyleImageResolver(async id => {
    if (!id.startsWith(COUNT)) return
    counts.add(id)
    drawCount(map, look(), id)
})
export const redrawCounts = (map, look) => { for (const id of counts) if (map.hasImage(id)) drawCount(map, look, id) }

export function openGroup(map, f) {
    map.getSource(f.source).getClusterExpansionZoom(f.properties.cluster_id).then(
        zoom => map.easeTo({ center: f.geometry.coordinates, zoom: Math.min(zoom + 0.2, 16), duration: 500 }), () => {})
    return { group: true }
}

export const putImage = (map, id, image, more) => map.hasImage(id) ? map.updateImage(id, image) : map.addImage(id, image, { pixelRatio: SCALE, ...more })
