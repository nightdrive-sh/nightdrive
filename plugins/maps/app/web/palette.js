// The map's colours from the desk's theme: `look` is { light, ground, primary, text } as the window has them
// (MapLook.qml), and every colour here is one of those mixed towards another, so a new theme colour recolours the map.

function rgb(hex) {
    const h = hex.replace('#', '')
    return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16))
}
function mix(a, b, share) {
    const x = rgb(a), y = rgb(b)
    return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * share).toString(16).padStart(2, '0')).join('')
}

// Water and woods keep a little of their own hue: all in the theme's, a lake and a park looked the same
const SEA = '#2f6fb0', WOOD = '#3f8f5a'

export function palette(look) {
    return look.light ? light(look) : dark(look)
}

function dark({ ground, primary, text }) {
    const land = mix(ground, '#ffffff', 0.05)
    return {
        land,
        built: mix(land, text, 0.035),
        wood: mix(land, WOOD, 0.11),
        water: mix(mix(ground, SEA, 0.22), primary, 0.07),
        waterLine: mix(mix(ground, SEA, 0.34), primary, 0.08),
        building: mix(land, text, 0.085),
        path: mix(land, text, 0.20),
        road: mix(land, text, 0.17),
        street: mix(land, text, 0.25),
        main: mix(mix(land, text, 0.34), primary, 0.12),
        motorway: mix(land, primary, 0.50),
        casing: mix(land, '#000000', 0.28),
        rail: mix(land, text, 0.28),
        border: mix(land, text, 0.62),
        label: mix(text, '#ffffff', 0.45),
        quiet: mix(land, text, 0.72),
        waterLabel: mix(mix(SEA, '#ffffff', 0.45), primary, 0.15),
        woodLabel: mix(WOOD, '#ffffff', 0.35),
        poi: mix(primary, '#ffffff', 0.25),
        halo: land
    }
}

function light({ primary }) {
    const land = mix('#f6f5f3', primary, 0.035), ink = mix('#26232b', primary, 0.15)
    return {
        land,
        built: mix(land, ink, 0.035),
        wood: mix(land, WOOD, 0.20),
        water: mix(mix('#ffffff', SEA, 0.36), primary, 0.10),
        waterLine: mix(mix('#ffffff', SEA, 0.46), primary, 0.10),
        building: mix(land, ink, 0.09),
        path: mix(land, ink, 0.24),
        road: '#ffffff',
        street: '#ffffff',
        main: mix('#ffffff', primary, 0.16),
        motorway: mix('#ffffff', primary, 0.48),
        casing: mix(land, ink, 0.18),
        rail: mix(land, ink, 0.32),
        border: mix(land, ink, 0.55),
        label: ink,
        quiet: mix(land, ink, 0.70),
        waterLabel: mix(SEA, ink, 0.25),
        woodLabel: mix(WOOD, ink, 0.35),
        poi: mix(primary, ink, 0.30),
        halo: '#ffffff'
    }
}
