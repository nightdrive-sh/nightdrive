.pragma library

// Where Ask Claude's field and card sit on a screen (AskClaudeStack.qml, #5486): at the bottom centre, lift px above
// the bottom bar (or the screen's edge), moved by the offset the user dragged it by, which is kept per screen. A pure
// function, so a test can check it without a desktop.

// s: { screenW, screenH, bottomInset (the bottom bar's height on this screen, else 0), w, h (the card's size), lift,
//      margin (the least room to a screen edge), off: { x, y } }. Returns { x, y }: the card's top left, kept on screen
//      (the card wins over the offset: a conversation that grows upward pushes it down rather than off the top).
function place(s) {
    var off = s.off || { x: 0, y: 0 }
    var x = Math.round((s.screenW - s.w) / 2 + (off.x || 0))
    var y = Math.round(s.screenH - s.bottomInset - s.lift - s.h + (off.y || 0))
    x = Math.max(s.margin, Math.min(x, s.screenW - s.w - s.margin))
    y = Math.max(s.margin, Math.min(y, s.screenH - s.h - s.margin))
    return { x: x, y: y }
}

// The offset that puts the card at its top left (x, y), as place() would show it there: what a drag leaves behind
function offsetOf(s, x, y) {
    return { x: Math.round(x - (s.screenW - s.w) / 2), y: Math.round(y - (s.screenH - s.bottomInset - s.lift - s.h)) }
}

// The saved places, { SCREEN: { x, y } }, from the file's text; anything unreadable is no place (the centre)
function parse(text) {
    var v = null
    try { v = JSON.parse(text) } catch (e) { return {} }
    if (!v || typeof v !== "object" || Array.isArray(v)) return {}
    var out = {}
    for (var k in v) {
        var p = v[k]
        if (p && typeof p.x === "number" && typeof p.y === "number" && isFinite(p.x) && isFinite(p.y))
            out[k] = { x: Math.round(p.x), y: Math.round(p.y) }
    }
    return out
}
