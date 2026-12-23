.pragma library

// A path as a file URL: each part escaped, as a # ? or % in a file's name would otherwise cut or change the path. ""
// for a name that isn't UTF-8, which QML can't hold: its photo shows by the thumbnail
function of(path) {
    try { return "file://" + path.split("/").map(encodeURIComponent).join("/") } catch (e) { return "" }
}

// A path as `photos --stdin` and Files' clipboard.py read it: "%" as "%25" and a byte that isn't UTF-8 (which Python
// gives as a lone surrogate) as "%XX", as in Files' Format.js
function wire(path) {
    return String(path).replace(/%|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]/g, m => m === "%" ? "%25" : m.length > 1 ? m
        : "%" + (m.charCodeAt(0) - 0xDC00).toString(16).toUpperCase())
}
