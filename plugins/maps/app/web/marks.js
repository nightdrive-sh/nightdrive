// The favourites on the map: an element each over it, which a new style (light, dark) doesn't take away. Their looks are
// index.html's; a click on one comes to map.js's asked(), as any on the map, and markOf() tells whose it is.
import * as maplibregl from './vendor/maplibre-gl.mjs'
import { family, inkMask, wideOf } from './ink.js'

const ICONS = 11        // the zoom level their icons and names show from; further off they are dots
let shown = []          // [{ marker, el, at, wide }]
let picked = ''         // the key of the picked one
let pill = null         // where the picked charging point is, [lng, lat]
let icons = ''          // the icons' font
let sorted = null       // the zoom the names were last fitted at

export const markOf = target => target instanceof Element && target.closest('.mark')?.dataset.key || ''

export function drawMarks(map, marks) {
    for (const m of shown) m.marker.remove()
    shown = !map ? [] : marks.map(m => {
        const el = document.createElement('div'), disc = document.createElement('i'), name = document.createElement('b')
        el.className = 'mark'
        el.dataset.key = m.key
        put(disc, m.glyph, { size: 14, family: icons }, 22, 22)
        name.textContent = m.name           // textContent: a name is data, never markup
        el.append(disc, name)
        const marker = new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat([m.lng, m.lat]).addTo(map)
        return { marker, el, at: marker.getLngLat(), wide: name.offsetWidth }
    })
    pickMark(map)
}
// The picked one is highlighted (index.html). By its key on whatever is its mark: where this computer is may be (here.js)
export function pickMark(map, key = picked) {
    picked = key
    if (!map) return
    for (const el of map.getContainer().querySelectorAll('.mark')) el.classList.toggle('picked', !!key && el.dataset.key === key)
    sorted = null
    zoomMarks(map)
}

// An icon or a letter in the middle of its disc, `wide` as the disc within its edge. `down`: px under the box's middle
function put(disc, text, font, wide, high, down) {
    const ink = document.createElement('u')
    ink.style.width = wide + 'px'
    ink.style.maskImage = inkMask(text, font, wide, high, down)
    disc.append(ink)
}
// One letter in a circle, several ("A, C") in a disc as wide as they need: an even number of px, as its middle is the place's.
// Their height is the first one's, as the comma hangs under them
function letterIn(disc, letter, look, down) {
    const font = { weight: 700, size: 13, family: family(look.font) + ', sans-serif', high: letter[0] }
    put(disc, letter, font, letter.length > 1 ? Math.max(20, 2 * Math.ceil((wideOf(letter, font) + 10) / 2)) : 20, 20, down)
}

// A route's places, [{ lng, lat, letter, end, beside }]: each its letter on a disc, the end's on the picked place's pin (pinOf). One
// that is on the way again has all its letters ("A, C") on one mark, as wide as they need.
// One with a mark of its own there (beside: how far up to clear it, px) has the disc over that, so both can be read
let ends = []
export function drawEnds(map, given, look) {
    for (const m of ends) m.remove()
    ends = []
    if (!map || !given) return
    for (const p of given) {
        if (p.end && !p.beside) { ends.push(pinOf(p, look, p.letter).addTo(map)); continue }
        const disc = document.createElement('div')
        disc.className = 'letter'
        letterIn(disc, p.letter, look)
        ends.push(new maplibregl.Marker({ element: disc, anchor: 'center', offset: [0, -(p.beside || 0)] }).setLngLat([p.lng, p.lat]).addTo(map))
    }
}
export function pinOf(at, look, letter = '') {
    const el = document.createElement('div'), edge = look.light ? '#ffffff' : look.ground
    el.innerHTML = `<svg style="display:block" width="30" height="38" viewBox="0 0 30 38"><path d="M15 36.5C9 28 2.5 22 2.5 14.5a12.5 12.5 0 0 1 25 0C27.5 22 21 28 15 36.5Z"
        fill="${look.primary}" stroke="${edge}" stroke-width="2"/>${letter ? '' : `<circle cx="15" cy="14.5" r="4.5" fill="${edge}"/>`}</svg>`
    if (letter) {
        const words = document.createElement('div')
        words.className = 'letter bare'
        letterIn(words, letter, look, -0.5)      // the pin's head is half a pixel over the letter's box
        el.append(words)
    }
    return new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([at.lng, at.lat])
}

// The picked charging point's pill (chargers.js) is on the map's canvas, under every element: a mark that would lie over its
// words is left out while it does
export function clearPill(map, given) {
    pill = given
    if (map) makeWay(map)
}
const PILL = [41, 19]       // half its width and height, px
function makeWay(map) {
    const zoom = map.getZoom(), px = 512 * 2 ** zoom, r = zoom < ICONS ? 7 : 13
    const p = pill && maplibregl.MercatorCoordinate.fromLngLat([pill[0], pill[1]])
    for (const m of shown) {
        const q = p && maplibregl.MercatorCoordinate.fromLngLat(m.at)
        m.el.classList.toggle('under', !!p && Math.abs(p.x - q.x) * px < PILL[0] + r && Math.abs(p.y - q.y) * px < PILL[1] + r)
    }
}

// In the window's look
export function lookMarks(map, look) {
    const css = map.getContainer().style
    const edge = look.light ? '#ffffff' : look.ground
    icons = family(look.icons)
    for (const [k, v] of Object.entries({ mark: look.primary, edge, ink: look.light ? '#2b2630' : look.text, ground: look.light ? '#ffffff' : look.ground,
                                         names: family(look.font) + ', sans-serif' })) css.setProperty('--' + k, v)
}
// The names that have room: one that would lie over another mark's icon or name waits until the map is closer. By the zoom
// alone, so a name doesn't come and go as the map is dragged
export function zoomMarks(map) {
    const zoom = map.getZoom()
    makeWay(map)
    map.getContainer().classList.toggle('far', zoom < ICONS)
    if (zoom < ICONS || sorted !== null && Math.abs(zoom - sorted) < 0.1) return
    sorted = zoom
    const px = 512 * 2 ** zoom, taken = []
    // The picked one's name first: it is always there, and the others' make room
    const spots = [...shown].sort((a, b) => (b.el.dataset.key === picked) - (a.el.dataset.key === picked)).map(m => {
        const p = maplibregl.MercatorCoordinate.fromLngLat(m.at), x = p.x * px, y = p.y * px
        taken.push([x - 14, y - 14, x + 14, y + 14, m])
        return [x - m.wide / 2 - 3, y + 14, x + m.wide / 2 + 3, y + 43, m]
    })
    for (const s of spots) {
        const clash = s[4].el.dataset.key !== picked && taken.some(t => t[4] !== s[4] && t[0] < s[2] && s[0] < t[2] && t[1] < s[3] && s[1] < t[3])
        s[4].el.classList.toggle('nameless', clash)
        if (!clash) taken.push(s)
    }
}
