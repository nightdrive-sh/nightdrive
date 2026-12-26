// Images drawn here for the marks, and what stands in the middle of one (a number, an icon, a letter): by its ink, the box
// its own strokes fill. A font's line, which text is otherwise placed by, leaves digits under the middle and an icon as far off as
// its drawing is from its square's, each by its own much.
// Even, so that a screen of 1 or 2 takes them down evenly round their middle
export const SCALE = 4
function canvasOf(wide, high, draw) {
    const canvas = document.createElement('canvas')
    canvas.width = wide * SCALE; canvas.height = high * SCALE
    const g = canvas.getContext('2d')
    g.scale(SCALE, SCALE)
    draw(g)
    return canvas
}
export const drawn = (wide, high, draw) => {
    const canvas = canvasOf(wide, high, draw)
    return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
}
export const family = name => `"${name.replace(/["\\]/g, '')}"`

// The middle of a text's ink from where it is written, for a font of 1 px. From its own pixels, big: measureText's box goes by
// the points its curves are drawn from, which on an icon (a house's roof) are outside its ink. Nor is the canvas as big
// as that box: WebKit gives an icon written by its name (the font's ligature "house") no height at all, so no ink was found and
// the icon went to its disc's upper right (#6036)
const BIG = 200, middles = new Map()
function middleOf(text, { weight = 400, family }) {
    const font = `${weight} ${BIG}px ${family}`, key = font + text
    if (middles.has(key)) return middles.get(key)
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d', { willReadFrequently: true })
    g.font = font
    const left = BIG / 2, up = BIG * 1.5
    const wide = canvas.width = Math.ceil(g.measureText(text).width) + BIG, high = canvas.height = BIG * 2
    g.font = font           // the new size cleared it
    g.fillText(text, left, up)
    const { data } = g.getImageData(0, 0, wide, high)
    let x0 = wide, x1 = 0, y0 = high, y1 = 0
    for (let y = 0, i = 3; y < high; y++) for (let x = 0; x < wide; x++, i += 4) if (data[i] > 127) {
        x0 = Math.min(x0, x); x1 = Math.max(x1, x + 1); y0 = Math.min(y0, y); y1 = Math.max(y1, y + 1)
    }
    const middle = x1 ? { x: ((x0 + x1) / 2 - left) / BIG, y: ((y0 + y1) / 2 - up) / BIG } : { x: 0, y: 0 }      // a space has none
    middles.set(key, middle)
    return middle
}

// `font` is { weight, size, family, high }, and x, y where its ink's middle goes; `high`: up and down, that of these letters
// alone. Written big and made smaller, as at its own size it
// goes to whole pixels
export function inked(g, text, font, x, y) {
    const { x: left } = middleOf(text, font), { y: up } = middleOf(font.high || text, font)
    g.save()
    g.translate(x, y); g.scale(font.size / BIG, font.size / BIG)
    g.rotate(0.0005)        // not seen, but written straight it goes to the nearest whole row of pixels
    g.font = `${font.weight || 400} ${BIG}px ${font.family}`
    g.textAlign = 'left'; g.textBaseline = 'alphabetic'
    g.fillText(text, -left * BIG, -up * BIG)
    g.restore()
}

export function wideOf(text, { weight = 400, size, family }) {
    const g = document.createElement('canvas').getContext('2d')
    g.font = `${weight} ${BIG}px ${family}`
    return g.measureText(text).width * size / BIG
}

// For an element over the map: the text as a mask as big as the box it is in the middle of (index.html), so its colour stays the
// CSS's. Text of its own there would go to the nearest whole pixel
const masks = new Map()
export function inkMask(text, font, wide, high, down = 0) {
    const key = JSON.stringify([text, font, wide, high, down])
    if (!masks.has(key)) masks.set(key, `url(${canvasOf(wide, high, g => inked(g, text, font, wide / 2, high / 2 + down)).toDataURL()})`)
    return masks.get(key)
}
