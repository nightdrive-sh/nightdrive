.pragma library

// Sizes, counts and times as Disk Usage writes them: decimal units as Files (and the disk's maker) count them, three
// figures at most ("182 GB", "4.6 GB", "812 kB")
function bytes(n) {
    const units = ["B", "kB", "MB", "GB", "TB", "PB"]
    let i = 0
    n = Math.max(0, n || 0)
    while (n >= 1000 && i < units.length - 1) { n /= 1000; i++ }
    return (i === 0 || n >= 100 ? Math.round(n) : n.toFixed(1)) + " " + units[i]
}

// 1234567 → "1,234,567"
function count(n) {
    return String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ",")
}

function plural(n, one, many) {
    return count(n) + " " + (n === 1 ? one : many)
}

// A share as a percentage: "38 %", "0.4 %", "< 0.1 %"
function percent(part, whole) {
    if (!whole) return ""
    const p = 100 * part / whole
    return p >= 10 ? Math.round(p) + " %" : p >= 0.1 ? p.toFixed(1) + " %" : part > 0 ? "< 0.1 %" : "0 %"
}

// Seconds since the epoch → "just now", "5 min ago", "3 h ago", "2 days ago"
function ago(t) {
    const s = Date.now() / 1000 - t
    if (s < 60) return "just now"
    if (s < 3600) return Math.floor(s / 60) + " min ago"
    if (s < 86400) return Math.floor(s / 3600) + " h ago"
    const d = Math.floor(s / 86400)
    return d === 1 ? "yesterday" : d + " days ago"
}

// A name that isn't UTF-8 (Latin-1 from an old USB stick, a Windows zip) comes in scan.py's JSON with each byte UTF-8
// can't take as a lone surrogate U+DC80–U+DCFF (Python's surrogateescape). Qt drops such a character when it puts the
// string in argv, and encodeURIComponent throws on it (#4821): _escaped keeps it as "%XX", the byte. As Files' Format.js.
function _escaped(m, rest) {
    return m.length === 1 && m.charCodeAt(0) >= 0xDC80 && m.charCodeAt(0) <= 0xDCFF
        ? "%" + (m.charCodeAt(0) - 0xDC00).toString(16).toUpperCase() : rest(m)
}
// An argument as lib/unwire.py reads it back into bytes: "%" as "%25" and such a byte as "%XX"
function wire(s) {
    return String(s).replace(/%|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]/g, m => _escaped(m, m => m === "%" ? "%25" : m))
}
function _component(s) {
    return s.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]|[^\uD800-\uDFFF]+/g, m => _escaped(m, encodeURIComponent))
}

// A path for a file: URL, each part encoded (a ' too, as it ends a GVariant string in ShowItems' argument)
function fileUrl(path) {
    return "file://" + path.split("/").map(p => _component(p).replace(/'/g, "%27")).join("/")
}
