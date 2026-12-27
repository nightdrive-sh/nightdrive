.pragma library
.import "Format.js" as Format

// What a change says once it is done (Ops, FileOfferActs), by its cli.py command, what it was of (OpJob's about) and its
// result: the same words when another window than the one that began it tells them, from its record (#6172).

function count(n, one) { return n === 1 ? one : n + " items" }
function _leftOut(d) { return d.skipped && d.skipped.length ? " (" + count(d.skipped.length, "1 item") + " left out: unsafe paths or links)" : "" }
function _made(d) { return count(d.made.length, Format.base(d.made[0] || "")) }
function _back(d) { return count(d.moved.length, Format.base((d.moved[0] || [""])[0])) }

function done(verb, about, d) {
    switch (verb) {
    case "copy": return "Copied " + _made(d)
    case "move":
    case "drop":              // cli.py's drop says which it was
        return d.made ? "Copied " + _made(d) : d.moved.length ? "Moved " + count(d.moved.length, Format.base(d.moved[0][0])) : "Already here"
    case "compress": return "Compressed into " + Format.base(d.made[0] || "")
    // What was left out of an archive as unsafe is said, not hidden
    case "extract": return "Extracted " + Format.base(d.made[0] || "") + _leftOut(d)
    case "extract-members": return "Took out " + _made(d) + " from " + Format.base(about.from) + _leftOut(d)
    case "version-restore": return d.replaced ? "Replaced " + about.what + ": the one before is in the trash" : "Restored " + Format.base(d.made[0] || "")
    case "move-back": return "Undone: moved back " + _back(d)
    case "offer-accept": {
        const pics = (d.converted || []).length
        return pics ? "Converted " + (pics === 1 ? "1 picture" : pics + " pictures") + (d.trashed.length ? ", the originals to the trash" : "")
                    : d.accepted === 1 ? "Made 1 change" : "Made " + d.accepted + " changes"
    }
    }
    return "Done"
}
// Stopped partway, or before anything was done: then there is nothing to say done, nor to undo
function stopped(verb, about, d) {
    // An undo stopped: its own undo is the rest of it, so what is left is said
    if (verb === "move-back") return "Stopped: " + (d.moved.length ? "moved back " + _back(d) + ", " : "") + count(d.left.length, d.left[0]) + " not moved back"
    const pics = (d.converted || []).length
    return !d.undo ? "Stopped" : verb === "offer-accept" && pics ? "Stopped after " + (pics === 1 ? "1 picture" : pics + " pictures")
                   : "Stopped: " + done(verb, about, d)
}
