.pragma library

// Paths on their way out of a window: as a file: URL for a picture, a drop or another program, and as an argument of a
// command. Shared by the apps, as Files, Disk Usage and the print panel each had the same.

// A name that isn't UTF-8 (Latin-1 from an old USB stick, a Windows zip) comes from the helpers' JSON with each byte
// UTF-8 can't take as a lone surrogate U+DC80–U+DCFF (Python's surrogateescape), and Qt drops such a character when
// it writes the string out, and encodeURIComponent throws on it (#4721). _escaped keeps it as "%XX", the byte.
function _escaped(m, rest) {
    return m.length === 1 && m.charCodeAt(0) >= 0xDC80 && m.charCodeAt(0) <= 0xDCFF
        ? "%" + (m.charCodeAt(0) - 0xDC00).toString(16).toUpperCase() : rest(m)
}
// An argument as unwire.py, Files' helpers and `nightdrive printers --wire` read it back into bytes: "%" as "%25" and
// such a byte as "%XX"
function wire(s) {
    return String(s).replace(/%|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]/g, m => _escaped(m, m => m === "%" ? "%25" : m))
}
// A name with such a byte: what goes to a command that can't take it back (Mail's IPC) is refused with a word
function raw(s) { return wire(s) !== String(s).replace(/%/g, "%25") }
function _component(s) {
    try { return encodeURIComponent(s) } catch (e) {}
    return s.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]|[^\uD800-\uDFFF]+/g, m => _escaped(m, encodeURIComponent))
}

// A path as a file URL, each part escaped: "#", "?" and "%" are a file name's too, and a bare "file://" + path read
// report#2.pdf as report (#4769). "" for none. path() is the way back, "" when it isn't a file's
function url(path) { return path ? "file://" + String(path).split("/").map(_component).join("/") : "" }
function path(u) {
    const s = String(u)
    if (!s.startsWith("file://")) return ""
    let p = s.slice(7)
    if (!p.startsWith("/")) p = p.slice(p.indexOf("/"))     // file://host/path
    try { return decodeURIComponent(p) } catch (e) { return _unescaped(p) }
}
// "%XX" back as url() and Files' clipboard.py write them: UTF-8 where the bytes are, and a byte that isn't as the lone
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
