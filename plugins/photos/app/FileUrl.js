.pragma library

// A path as a file URL: each part escaped, as a # ? or % in a file's name would otherwise cut or change the path. ""
// for a name that isn't UTF-8, which QML can't hold: its photo shows by the thumbnail
function of(path) {
    try { return "file://" + path.split("/").map(encodeURIComponent).join("/") } catch (e) { return "" }
}
