.pragma library
// Each track's own colour: the theme's primary turned around the colour wheel by the track's id, so the colours follow
// the theme and a track keeps its colour when others are added, moved or deleted. The first six are sixths of the wheel
// in an order that keeps neighbours apart (a golden-ratio step made the 2nd and 5th both green); the next six fall
// between them, and so on.
const ORDER = [0, 3, 1, 4, 2, 5]

function of(primary, id) {
    const k = Math.max(1, id) - 1
    const turn = ORDER[k % 6] / 6 + (Math.floor(k / 6) % 2) / 12 + Math.floor(k / 12) / 24
    const hue = ((primary.hslHue < 0 ? 0 : primary.hslHue) + turn) % 1
    return Qt.hsla(hue, Math.max(0.55, primary.hslSaturation), Math.min(0.68, Math.max(0.6, primary.hslLightness)), 1)
}

// A note-effect group's colour (#5367): the track's turned round the wheel between the sixths a linked copy's pattern
// takes (RollRegions colorOf), so an effect's tile isn't read as a copy's tab; the first groups' far from the track's
// (three quarters round, then five twelfths), so their tiles stand out on its notes
function ofNoteFx(trackColor, id) { return of(trackColor, Math.max(1, id) + 9) }
