.pragma library

// The pictures pasted into a message (#3937, lib/paste.py) go to Claude as lines of their own after its words,
// "[Image: /…/pasted-2026-11-30-112005.png]", as a terminal names a pasted picture: Claude reads the file by that path.
// The thread shows them back as thumbnails, not as those lines. Pure, so Tasks' lib/paste_test.py runs it in node.

const MARK = /^\[Image: (\/[^\]\n]+)\]$/

// The message sent: its words, then one line per picture
function join(text, files) {
    const lines = (files || []).map(f => "[Image: " + f.path + "]")
    return [text || ""].concat(lines).filter(l => l !== "").join("\n\n")
}

// A message of yours as the thread shows it: its words without the picture lines, and the pictures as FileRefs takes
// them ({path, name})
function split(text) {
    const words = [], files = []
    for (const line of (text || "").split("\n")) {
        const m = MARK.exec(line.trim())
        if (m) files.push({ path: m[1], name: m[1].slice(m[1].lastIndexOf("/") + 1) })
        else words.push(line)
    }
    return { text: words.join("\n").trim(), files: files }
}
