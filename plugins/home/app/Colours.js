.pragma library
// A light's colour and warmth as the screen shows them (#5068): for its swatch and its panel (ColourPanel).

// The colours offered: round the wheel, at what a lamp can show, not a screen's
const OFFERED = [{ name: "Red", color: "#ff4030" }, { name: "Orange", color: "#ff9030" }, { name: "Yellow", color: "#ffd040" },
    { name: "Lime", color: "#b0ff50" }, { name: "Green", color: "#50ff70" }, { name: "Turquoise", color: "#50ffd8" },
    { name: "Sky", color: "#50c0ff" }, { name: "Blue", color: "#4860ff" }, { name: "Violet", color: "#9050ff" },
    { name: "Pink", color: "#ff60d0" }, { name: "Rose", color: "#ff7090" }]

function hex(rgb) { return "#" + rgb.map(v => ("0" + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2)).join("") }
function rgb(hexed) { return [1, 3, 5].map(i => parseInt(hexed.slice(i, i + 2), 16)) }

// White light of k kelvin on a screen (Tanner Helland's fit of the black body)
function warmth(k) {
    const t = k / 100
    return hex([t <= 66 ? 255 : 329.7 * Math.pow(t - 60, -0.1332),
                t <= 66 ? 99.47 * Math.log(t) - 161.12 : 288.12 * Math.pow(t - 60, -0.0755),
                t >= 66 ? 255 : t <= 19 ? 0 : 138.52 * Math.log(t - 10) - 305.04])
}

// What a light shows now, "" when Home Assistant doesn't say
function shown(light) { return light.warmth ? warmth(light.warmth) : light.rgb ? hex(light.rgb) : "" }

// The offered colour nearest to the light's own, -1 while it shows a white
function current(light) {
    if (!light || light.warmth || !light.rgb) return -1
    let best = -1, far = 90 * 90       // further than this isn't it
    OFFERED.forEach((o, i) => {
        const d = rgb(o.color).reduce((sum, v, j) => sum + (v - light.rgb[j]) * (v - light.rgb[j]), 0)
        if (d < far) { far = d; best = i }
    })
    return best
}
