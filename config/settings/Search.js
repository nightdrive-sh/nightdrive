.pragma library
.import "Rank.js" as Rank

// The search over every setting (docs/settings.md): rows by their name, then by their words, section and page, ranked as the
// launcher's search. A page comes too, by its own name, unless a row of it has the same.
// → [{ id, page, row, name, glyph, where }], where: "Appearance › Top bar", row "" for a page
function find(pages, query) {
    const q = Rank.fold(query.trim())
    if (q === "") return []
    const hits = []
    const add = (tier, hit) => { if (tier >= 0) hits.push({ tier: tier, at: hits.length, hit: hit }) }
    for (const p of pages) {
        if (!p.rows.some(r => r.name === p.name))
            add(Rank.tier(p.name, p.words, q, true), { id: p.id, page: p.id, row: "", name: p.name, glyph: p.glyph, where: "" })
        for (const r of p.rows) {
            const where = [p.name, r.section].filter(s => s !== "" && s !== r.name)
            add(Rank.tier(r.name, [r.words, r.section, p.name].join(" "), q, true),
                { id: r.id, page: p.id, row: r.id, name: r.name, glyph: r.glyph, where: where.join(" › ") })
        }
    }
    // By rank, else in the sidebar's order
    return hits.sort((a, b) => a.tier - b.tier || a.at - b.at).map(h => h.hit)
}
