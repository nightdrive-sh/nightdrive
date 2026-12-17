.pragma library
// An icon picker's list and search (#4814), kept apart from IconPicker.qml so a Node test (icon_search_test.py) checks
// what a word finds. data is config/quickshell/icon-words.json: { icons: [[name, words]] }, each glyph of the font once
// under Lucide's own name, its words Lucide's tags (English) and its old names.

// The picker's list: the suggested names first, in their order (a project's usual icons), then every other icon by name.
// Each entry carries what a search looks in, lowercased once here rather than on every key: the name's parts (shopping
// and cart of shopping-cart) and its words, each as a list and as one text.
function entries(data, suggested) {
    const byName = {}
    for (const [name, words] of (data && data.icons) || []) {
        const parts = name.split("-"), tags = String(words || "").toLowerCase().split(/\s+/).filter(w => w)
        byName[name] = { name: name, parts: parts, tags: tags, hay: parts.concat(tags).join(" ") }
    }
    const first = (suggested || []).filter(n => byName[n])
    const rest = Object.keys(byName).filter(n => first.indexOf(n) < 0).sort()
    return first.concat(rest).map(n => byName[n])
}

// How well one word fits an entry, best 0: a part of its name, one of its words, the start of either, anywhere (so
// "email" puts mail, tagged email, before voicemail, which only holds the letters); -1 none
function fit(e, w) {
    if (e.parts.indexOf(w) >= 0) return 0
    if (e.tags.indexOf(w) >= 0) return 1
    if (e.parts.some(p => p.startsWith(w))) return 2
    if (e.tags.some(t => t.startsWith(w))) return 3
    return e.hay.indexOf(w) >= 0 ? 4 : -1
}

// The names that hold every word of the query, the best fits first and otherwise in the list's order. An empty query
// is the whole list.
function filter(list, query) {
    const words = String(query || "").toLowerCase().split(/[\s-]+/).filter(w => w)    // shopping-cart as its parts
    if (!words.length) return list.map(e => e.name)
    const found = []
    for (let i = 0; i < list.length; i++) {
        let worst = 0
        for (const w of words) {
            const f = fit(list[i], w)
            if (f < 0) { worst = -1; break }
            worst = Math.max(worst, f)
        }
        if (worst >= 0) found.push({ name: list[i].name, fit: worst, at: i })
    }
    found.sort((a, b) => a.fit - b.fit || a.at - b.at)
    return found.map(f => f.name)
}
