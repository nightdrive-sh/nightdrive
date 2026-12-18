.pragma library
// What an app's Claude conversation added, read from its thread's line (#5469): the app tells it as it adds (its tool,
// the window's accept of a proposal: claude_chat.added → `tasks chat added`), and `chat show` puts it where it happened
// (Tasks' added_card.things): {role: "assistant", kind: "added", text, from: {kind: "items", items: [{ref, title}]}}.
// ClaudeSaid draws each as a ClaudeItemCard, with what the app's itemLook(ref) gives of it now.

// The things a line added, [{ref, title}]; [] for any other line (a task's card, from.kind "added", is Tasks' own)
function items(line) {
    const from = line && line.kind === "added" ? line.from : null
    if (!from || from.kind !== "items" || !Array.isArray(from.items)) return []
    return from.items.filter(i => i && typeof i.ref === "string" && i.ref !== "")
                     .map(i => ({ ref: i.ref, title: typeof i.title === "string" ? i.title : "" }))
}

// A line of facts: the app's list joined, the empty ones left out ("88 × 44 × 18 mm  ·  1 h 23 min")
function facts(given) {
    if (Array.isArray(given)) return given.filter(f => f !== null && f !== undefined && String(f).trim() !== "").join("  ·  ")
    return typeof given === "string" ? given : ""
}

// A picture's path as an Image's source: a path's parts encoded (a name with # or spaces), a URL as it is
function source(picture) {
    if (!picture || typeof picture !== "string") return ""
    if (/^[a-z][a-z0-9+.-]*:/i.test(picture)) return picture
    return "file://" + picture.split("/").map(encodeURIComponent).join("/")
}

// What the card shows of one: look is the app's itemLook(ref) ({name, facts, picture, glyph, struck}; null: gone from
// the app), undefined when the app gives no itemLook (its title from the line, and nothing to open). struck: still
// there and opens, but over (Tasks' task done, #5470), its name struck through as a gone one's
function shown(item, look, glyph) {
    const known = look !== undefined
    const gone = known && !look
    const l = look || {}
    return {
        ref: item.ref,
        name: l.name || item.title || item.ref,
        facts: gone ? "No longer here" : facts(l.facts),
        picture: gone ? "" : source(l.picture),
        glyph: l.glyph || glyph || "package",
        gone: gone,
        struck: gone || !!l.struck,
        opens: known && !gone
    }
}
