.pragma library

// Files' small pure helpers: sizes in words, a row's glyph, the list's order and paths as file URLs and back.

// Bytes as GNOME and macOS give them (1000s, not 1024s): 812 B, 3 kB, 2.4 MB
function size(n) {
    if (n === undefined || n === null || n < 0) return ""
    if (n < 1000) return n + " B"
    const units = ["kB", "MB", "GB", "TB"]
    let v = n / 1000, i = 0
    while (v >= 1000 && i < units.length - 1) { v /= 1000; i++ }
    return (v < 10 ? v.toFixed(1) : Math.round(v)) + " " + units[i]
}

const IMAGE = ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "avif", "heic", "heif", "tif", "tiff", "ico"]
const KINDS = [
    [IMAGE, "file-image"],
    [["mp3", "flac", "ogg", "opus", "wav", "m4a", "aac"], "file-audio"],
    [["mp4", "mkv", "webm", "mov", "avi", "mpeg", "ogv"], "file-video"],
    [["zip", "tar", "gz", "tgz", "xz", "bz2", "zst", "7z", "rar"], "file-archive"],
    [["pdf", "md", "txt", "doc", "docx", "odt", "rtf", "epub"], "file-text"],
    [["xls", "xlsx", "ods", "csv"], "file-spreadsheet"],
    [["json"], "file-json"],
    [["py", "js", "ts", "qml", "sh", "lua", "c", "h", "cpp", "rs", "go", "php", "rb", "java", "css", "html", "xml", "yml", "yaml", "toml"], "file-code"]
]
// A sound's or video's length, or a place in it: 3:07, 1:02:05
function length(seconds) {
    const s = Math.max(0, Math.floor(seconds || 0))
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = String(s % 60).padStart(2, "0")
    return h ? h + ":" + String(m).padStart(2, "0") + ":" + sec : m + ":" + sec
}
function suffix(name) {
    const i = name.lastIndexOf(".")
    return i > 0 ? name.slice(i + 1).toLowerCase() : ""
}
function isImage(name) { return IMAGE.indexOf(suffix(name)) >= 0 }
// What lib/thumbs.py draws a thumbnail of (its kind(); thumbs_asked_test.py holds the two together)
const DRAWN = IMAGE.concat(["pdf", "mp4", "mkv", "webm", "mov", "avi", "mpeg", "ogv", "m4v", "3mf", "stl", "gcode", "gco"])
function isDrawn(name) { return DRAWN.indexOf(suffix(name)) >= 0 }
// The URL the previews draw a picture file's peek (lib/peek.py) from: the file itself, or for a kind Qt can't read
// (HEIC, AVIF) the picture peek drew of it, "" when it couldn't (#5153). file: an archive member's or a version's copy
function imageUrl(info) {
    if (info.decoded !== undefined) return info.decoded ? url(info.decoded) : ""
    return url(info.file || info.path)
}
// What lib/unpack.py unpacks (its SUFFIXES): ⏎ and e extract these rather than open them
function isArchive(name) { return /\.(zip|tar|tgz|tbz2?|txz|tar\.(gz|bz2|xz))$/i.test(name) }
function glyph(row) {
    if (row.dir) return "folder"
    const s = suffix(row.name)
    for (const k of KINDS) if (k[0].indexOf(s) >= 0) return k[1]
    return "file"
}

// Names in the order people count: "img2" before "img10", case left aside. A name's parts are split once (_key):
// splitting both names with a regex on every comparison cost ~5 µs each, which 20 000 names multiplied (#4867).
function _key(name) {
    const parts = name.toLowerCase().match(/(\d+)|(\D+)/g) || []
    return { name: name, parts: parts, nums: parts.map(p => /^\d/.test(p) ? parseInt(p, 10) : NaN) }
}
function _natural(a, b) {
    const x = a.parts, y = b.parts
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
        const p = x[i], q = y[i]
        if (p === q) continue
        const np = a.nums[i], nq = b.nums[i]
        if (np === np && nq === nq) {           // both numbers (NaN isn't equal to itself)
            const d = np - nq
            if (d !== 0) return d
            continue
        }
        return p < q ? -1 : 1
    }
    return x.length - y.length || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0)
}

// A merge sort, O(n log n) whatever the order it is given. QML's Array.prototype.sort isn't: a sorted list with a few
// rows after it (the folder model's order once files come into a folder already read) took ~n²/12 comparisons, and
// 17 000 rows two minutes with the window not responding (#4867). Stable, as the rows' tie-break needs no more.
function sorted(items, cmp) {
    let a = items.slice(), b = new Array(a.length)
    for (let w = 1; w < a.length; w *= 2) {
        for (let lo = 0; lo < a.length; lo += 2 * w) {
            const mid = Math.min(lo + w, a.length), hi = Math.min(lo + 2 * w, a.length)
            let i = lo, j = mid, k = lo
            while (i < mid && j < hi) b[k++] = cmp(a[j], a[i]) < 0 ? a[j++] : a[i++]
            while (i < mid) b[k++] = a[i++]
            while (j < hi) b[k++] = a[j++]
        }
        const t = a; a = b; b = t
    }
    return a
}

// The list's order: folders first, then by the field (name, modified, size, type), the name breaking ties.
// Newest and largest come first, as one looks for those; reversed turns any of them round.
function order(rows, by, reversed) {
    const dir = reversed ? -1 : 1
    const items = rows.map(r => ({ r: r, name: _key(r.name), type: by === "type" ? _key(suffix(r.name)) : null }))
    return sorted(items, (x, y) => {
        const a = x.r, b = y.r
        if (a.dir !== b.dir) return a.dir ? -1 : 1
        let d = 0
        if (by === "modified") d = b.modified - a.modified
        else if (by === "size") d = a.dir ? 0 : b.size - a.size
        else if (by === "type") d = _natural(x.type, y.type)
        return dir * (d || _natural(x.name, y.name))
    }).map(x => x.r)
}

// A name that isn't UTF-8 (Latin-1 from an old USB stick, a Windows zip) comes from the helpers' JSON with each byte
// UTF-8 can't take as a lone surrogate U+DC80–U+DCFF (Python's surrogateescape), and Qt drops such a character when
// it writes the string out, and encodeURIComponent throws on it (#4721). _escaped keeps it as "%XX", the byte.
function _escaped(m, rest) {
    return m.length === 1 && m.charCodeAt(0) >= 0xDC80 && m.charCodeAt(0) <= 0xDCFF
        ? "%" + (m.charCodeAt(0) - 0xDC00).toString(16).toUpperCase() : rest(m)
}
// A helper's argument as lib/cli.py and clipboard.py read it from stdin: "%" as "%25" and such a byte as "%XX"
function wire(s) {
    return String(s).replace(/%|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]/g, m => _escaped(m, m => m === "%" ? "%25" : m))
}
// A name with such a byte: what goes to a command that can't take it back (Mail's IPC) is refused with a word
function raw(s) { return wire(s) !== String(s).replace(/%/g, "%25") }
function _component(s) {
    try { return encodeURIComponent(s) } catch (e) {}
    return s.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]|[^\uD800-\uDFFF]+/g, m => _escaped(m, encodeURIComponent))
}

// A path as a file URL, each part escaped ("#" and "?" are a file name's too), and back
function url(path) { return "file://" + path.split("/").map(_component).join("/") }
function path(u) {
    const s = String(u)
    if (!s.startsWith("file://")) return ""
    let p = s.slice(7)
    if (!p.startsWith("/")) p = p.slice(p.indexOf("/"))     // file://host/path
    try { return decodeURIComponent(p) } catch (e) { return _unescaped(p) }
}
// "%XX" back as url() and clipboard.py write them: UTF-8 where the bytes are, and a byte that isn't as the lone
// surrogate the helpers read as that byte (#4721); a pasted or dropped Latin-1 name was left out
function _unescaped(p) {
    return p.replace(/(%[0-9A-Fa-f]{2})+/g, run => {
        const b = run.slice(1).split("%").map(h => parseInt(h, 16))
        let out = "", i = 0
        while (i < b.length) {
            const n = b[i] < 0x80 ? 1 : b[i] >= 0xF0 ? 4 : b[i] >= 0xE0 ? 3 : b[i] >= 0xC2 ? 2 : 0
            if (n) {
                try { out += decodeURIComponent(run.substr(i * 3, n * 3)); i += n; continue } catch (e) {}
            }
            out += String.fromCharCode(0xDC00 + b[i])
            i++
        }
        return out
    })
}
function parent(p) {
    if (p === "/") return "/"
    const i = p.lastIndexOf("/")
    return i <= 0 ? "/" : p.slice(0, i)
}
function base(p) { return p === "/" ? "/" : p.slice(p.lastIndexOf("/") + 1) }
function join(dir, name) { return dir === "/" ? "/" + name : dir + "/" + name }
