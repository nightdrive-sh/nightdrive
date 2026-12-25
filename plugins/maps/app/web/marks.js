// The favourites on the map: an element each over it, which a new style (light, dark) doesn't take away. Their looks are
// index.html's; a click on one comes to map.js's asked(), as any on the map, and markOf() tells whose it is.
import * as maplibregl from './vendor/maplibre-gl.mjs'

const ICONS = 11, NAMES = 13.5      // the zoom levels their icons and names show from: names of one town's would lie over each other
let shown = []

export const markOf = target => target instanceof Element && target.closest('.mark')?.dataset.key || ''

export function drawMarks(map, marks) {
    for (const m of shown) m.remove()
    shown = !map ? [] : marks.map(m => {
        const el = document.createElement('div'), disc = document.createElement('i'), name = document.createElement('b')
        el.className = 'mark'
        el.dataset.key = m.key
        disc.textContent = m.glyph          // textContent: a name is data, never markup
        name.textContent = m.name
        el.append(disc, name)
        return new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat([m.lng, m.lat]).addTo(map)
    })
}

// In the window's look
export function lookMarks(map, look) {
    const css = map.getContainer().style, quote = s => '"' + s.replace(/["\\]/g, '') + '"'
    const edge = look.light ? '#ffffff' : look.ground
    for (const [k, v] of Object.entries({ mark: look.primary, edge, ink: look.light ? '#2b2630' : look.text, ground: look.light ? '#ffffff' : look.ground,
                                         icons: quote(look.icons), names: quote(look.font) + ', sans-serif' })) css.setProperty('--' + k, v)
}
export function zoomMarks(map) {
    const is = map.getContainer().classList, zoom = map.getZoom()
    is.toggle('far', zoom < ICONS)
    is.toggle('nameless', zoom < NAMES)
}
