// What the layers of many marks share (chargers.js, services.js): marks close together gather into a ring with how many it
// holds, which a click opens by going nearer; and images drawn here, as a style has none of its own.
export const inks = look => ({ ground: look.light ? '#ffffff' : look.ground, text: look.light ? '#2b2630' : look.text, go: look.light ? look.goDark : look.go })

// The ring and its number: two layers, as other marks may come between them. `ring` is its colour
export const groupRing = (id, source, look, ring) => ({ id, type: 'circle', source, filter: ['has', 'point_count'],
    paint: { 'circle-radius': ['step', ['get', 'point_count'], 13, 10, 15, 100, 18, 1000, 22], 'circle-color': inks(look).ground,
             'circle-stroke-color': ring, 'circle-stroke-width': 2.5 } })
// Its padding is the ring's, so no mark lies over one
export const groupCount = (id, source, look, font) => ({ id, type: 'symbol', source, filter: ['has', 'point_count'],
    layout: { 'text-field': ['to-string', ['get', 'point_count']], 'text-font': [font + ' Bold'], 'text-size': 12, 'text-allow-overlap': true, 'text-padding': 9 },
    paint: { 'text-color': inks(look).text } })

export function openGroup(map, f) {
    map.getSource(f.source).getClusterExpansionZoom(f.properties.cluster_id).then(
        zoom => map.easeTo({ center: f.geometry.coordinates, zoom: Math.min(zoom + 0.2, 16), duration: 500 }), () => {})
    return { group: true }
}

export const SCALE = 3
export function drawn(wide, high, draw) {
    const canvas = document.createElement('canvas')
    canvas.width = wide * SCALE; canvas.height = high * SCALE
    const g = canvas.getContext('2d')
    g.scale(SCALE, SCALE)
    draw(g)
    return g.getImageData(0, 0, canvas.width, canvas.height)
}
export const putImage = (map, id, image, more) => map.hasImage(id) ? map.updateImage(id, image) : map.addImage(id, image, { pixelRatio: SCALE, ...more })
