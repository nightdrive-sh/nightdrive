.pragma library

// What can be printed (Files' ⌘P and its preview's Print, AppPrintPanel): the same kinds `nightdrive printers print` takes
// (config/printers/send.py: DIRECT_TYPES and OFFICE_EXT), told here by the name alone, so the panel can say at once
// what it leaves out. A name without an ending is let through: the command looks at its content (a README, a script).
// GIF, BMP, WebP, HEIC and AVIF go too: the command turns them into a PNG first, as CUPS has no filter for them (HEIC
// and AVIF by GdkPixbuf, which Fedora's ImageMagick doesn't read them for, #5153).
//   kind(name) → "direct" (PDF, PostScript, a picture, a text), "office" (through LibreOffice) or "" (not printable)

const DIRECT = ["pdf", "ps", "eps",
    "png", "jpg", "jpeg", "gif", "webp", "bmp", "heic", "heif", "avif", "tif", "tiff", "svg", "pnm",
    "txt", "md", "csv", "log", "json", "xml", "yml", "yaml", "toml", "ini", "conf",
    "py", "js", "ts", "qml", "sh", "lua", "c", "h", "cpp", "rs", "go", "php", "rb", "java", "css", "html"]
const OFFICE = ["odt", "ods", "odp", "odg", "fodt", "fods", "doc", "docx", "rtf", "xls", "xlsx",
    "ppt", "pptx", "pages", "numbers", "key", "wpd", "pub", "vsd", "vsdx"]

function kind(name) {
    const dot = name.lastIndexOf(".")
    if (dot <= 0) return "direct"              // no ending (or a hidden file's own name): the command decides
    const s = name.slice(dot + 1).toLowerCase()
    if (DIRECT.indexOf(s) >= 0) return "direct"
    if (OFFICE.indexOf(s) >= 0) return "office"
    return ""
}

// The rows that can go: files of a printable kind; Office ones only with LibreOffice there. A row with pdf: true is one
// the app has read as a PDF whatever its name ends in (Viewer's scan.2024): the command tells it by its content too
function split(rows, hasOffice) {
    const ok = [], left = []
    for (const r of rows) {
        const k = r.dir ? "" : r.pdf ? "direct" : kind(r.name)
        if (k === "direct" || (k === "office" && hasOffice)) ok.push(r)
        else left.push(r)
    }
    return { ok: ok, left: left }
}

// "1-3, 5, 8-" as lp -P takes it (send.py's PAGES_RE); empty is every page
function pagesOk(text) {
    const t = text.replace(/\s+/g, "")
    return t === "" || /^\d+(-\d*)?(,\d+(-\d*)?)*$/.test(t)
}
