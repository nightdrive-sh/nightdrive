.pragma library

// Dropped file:// URLs as local paths, one way for every drop in the window (#4769). The other way: the kit's FilePath.js

// A dropped URL's local path, or "" when it isn't a local file's (a web link): file:///p and file://localhost/p
function toPath(url) {
    const u = String(url || "")
    if (!/^file:\/\//i.test(u)) return ""
    let rest = u.slice(7)
    if (/^localhost\//i.test(rest)) rest = rest.slice(9)
    if (!rest.startsWith("/")) return ""                 // another host's file: not ours to read
    try { return decodeURIComponent(rest) } catch (e) { return "" }    // a lone % that isn't an escape
}

// The local paths among dropped URLs (QML's drop.urls: url objects or strings)
function paths(urls) {
    return Array.from(urls || []).map(u => toPath(u.toString())).filter(p => p.length > 0)
}

// A drop's URLs. A drag from within the app (a QML Drag) carries none, as its mimeData is only for a drag to another
// program: an item that drags files there gives them as its dropUrls (page_drop_test.py's carrier, #4954)
function dropped(d) {
    const urls = Array.from(d.urls || [])
    return urls.length ? urls : Array.from((d.source && d.source.dropUrls) || [])
}

// A drop's words, "" with none: its text, else its web links (a browser often gives no text). dropText as dropUrls above
function words(d) {
    const text = d.hasText ? d.text : String((d.source && d.source.dropText) || "")
    if (text.trim()) return text
    return dropped(d).map(u => u.toString()).filter(u => /^https?:/.test(u)).join("\n")
}
