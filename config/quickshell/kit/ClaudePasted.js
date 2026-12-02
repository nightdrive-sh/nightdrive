.pragma library

// The files pasted or dropped into a message (#3937, #4172; lib/paste.py) go to Claude as lines of their own after its
// words: "[Image: /…/pasted-2026-11-30-112005.png]" for a picture, as a terminal names a pasted one, and
// "[File: /…/notes.pdf]" for another file. Claude reads the file by that path. The thread shows them back as thumbnails
// and file chips, not as those lines. Pure, so Tasks' lib/paste_test.py runs it in node.

const MARK = /^\[(Image|File): (\/[^\]\n]+)\]$/
const PICTURE = /\.(png|jpe?g|gif|webp|svg|bmp)$/i

// A picture by what paste.py said of it, else by its name (one pasted before #4172 has no image)
function isPicture(f) { return f.image !== undefined ? !!f.image : PICTURE.test(f.path || "") }

// The message sent: its words, then one line per file
function join(text, files) {
    const lines = (files || []).map(f => (isPicture(f) ? "[Image: " : "[File: ") + f.path + "]")
    return [text || ""].concat(lines).filter(l => l !== "").join("\n\n")
}

// A message of yours as the thread shows it: its words without the file lines, and the files as AppFileRefs takes
// them ({path, name, image})
function split(text) {
    const words = [], files = []
    for (const line of (text || "").split("\n")) {
        const m = MARK.exec(line.trim())
        if (m) files.push({ path: m[2], name: m[2].slice(m[2].lastIndexOf("/") + 1), image: m[1] === "Image" })
        else words.push(line)
    }
    return { text: words.join("\n").trim(), files: files }
}
