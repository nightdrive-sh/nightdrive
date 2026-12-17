.pragma library

// A path as a file URL: each part escaped, as a # ? or % in a file's name would otherwise cut or change the path
function of(path) { return "file://" + path.split("/").map(encodeURIComponent).join("/") }
