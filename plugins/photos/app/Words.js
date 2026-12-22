.pragma library

// 5 120: a narrow space that doesn't break, as the thousands' mark differs from land to land
function number(n) { return String(n).replace(/\B(?=(\d{3})+$)/g, "\u202f") }
function photos(n) { return number(n) + (n === 1 ? " photo" : " photos") }

// 4.2 MB, as `photos info` says it
function size(bytes) {
    return bytes >= 1e6 ? (bytes / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1e3)) + " kB"
}
