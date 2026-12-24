.pragma library

// A level (0…1) a key's step on, down with dir -1: to the next 5 %, from one between them too (33 % → 35 or 30)
function next(value, dir) {
    const p = Math.round(value * 100)
    const n = dir > 0 ? (Math.floor(p / 5) + 1) * 5 : (Math.ceil(p / 5) - 1) * 5
    return Math.max(0, Math.min(100, n)) / 100
}
