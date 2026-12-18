import QtQuick
import qs
import qs.kit

// The text selected with the mouse in an article or a book (#5411), one per view (Pages.qml, ArticleScroll.qml), across
// its blocks: the headline and standfirst too (HeroText.qml), each a TextEdit that adds itself here with its key, its
// place in the text (the opening's below 0, then the blocks' indexes). A selection runs from one { k, p } to another,
// p a place in that text's words; each text shows its share, so a paragraph split across two columns shows it in both,
// and a page made later (a turn) shows it as it comes. SelectArea.qml turns the pointer into places here.
// To the window it is one selection, as AppText's are (AppSelection: selectedText, deselect, copy): ⌘C copies it.
Item {
    id: sel
    property var app: null                  // say(): the window's note
    property var texts: []                  // not a list model: nothing binds to it
    property var from: null                 // { k, p }: where the drag began
    property var to: null
    property string selectedText: ""

    function add(t) { texts.push(t); showIn(t) }
    function remove(t) {
        const i = texts.indexOf(t)
        if (i >= 0) texts.splice(i, 1)
    }

    function before(x, y) { return x.k !== y.k ? x.k < y.k : x.p < y.p }
    readonly property bool has: !!from && !!to && (from.k !== to.k || from.p !== to.p)
    function span() { return before(from, to) ? [from, to] : [to, from] }
    // A text's share: from the start's place in its first, to the end's in its last, whole between
    function showIn(t) {
        if (t.measure) return
        if (!has) { t.show(0, 0); return }
        const [a, b] = span()
        if (t.key < a.k || t.key > b.k) t.show(0, 0)
        else t.show(t.key === a.k ? a.p : 0, t.key === b.k ? b.p : t.size())
    }

    function select(a, b) {
        from = a; to = b
        for (const t of texts) showIn(t)
        selectedText = has ? collect() : ""
        AppSelection.took(sel)
    }
    function deselect() { if (from || to) select(null, null) }
    // The blocks' words, a paragraph's break between them. A block on a page not made is read from the measured copy
    // (Pages.qml's); a picture has no text and is passed over
    function collect() {
        const [a, b] = span()
        const by = {}
        for (const t of texts) if (t.key >= a.k && t.key <= b.k && !(t.key in by)) by[t.key] = t
        const keys = Object.keys(by).map(Number).sort((x, y) => x - y)
        return keys.map(k => by[k].plain(k === a.k ? a.p : 0, k === b.k ? b.p : by[k].size()).trim())
                   .filter(s => s !== "").join("\n\n")
    }
    function copy() {
        if (!selectedText) return
        clip.copy(selectedText)
        if (app && app.say) app.say("Copied")
    }
    ClipCopy { id: clip }

    // The text at pt (in item's coordinates) and its place: the one under it, else the nearest one shown (between
    // paragraphs, past a column's end), its place where pt would be inside it. Only texts on the item's own area: a
    // page beside this one (the pages' ListView keeps the next made) isn't, nor one drawn unseen (opacity 0: the
    // opening Pages.qml measures, at the area's top). null where none is.
    function seen(t) {
        for (let i = t; i; i = i.parent) if (i.opacity <= 0) return false
        return true
    }
    function at(item, pt) {
        let best = null, dist = Infinity
        for (const t of texts) {
            const h = t.hit
            if (t.measure || !t.visible || !h || !h.visible || h.width <= 0 || h.height <= 0 || !seen(t)) continue
            const r = h.mapToItem(item, 0, 0)
            if (r.x + h.width <= 0 || r.x >= item.width || r.y + h.height <= 0 || r.y >= item.height) continue
            const dx = Math.max(r.x - pt.x, 0, pt.x - (r.x + h.width))
            const dy = Math.max(r.y - pt.y, 0, pt.y - (r.y + h.height))
            const d = dx * dx + dy * dy
            if (d < dist) {
                dist = d
                const x = Math.max(r.x, Math.min(r.x + h.width - 1, pt.x)), y = Math.max(r.y, Math.min(r.y + h.height - 1, pt.y))
                best = { t: t, inside: d === 0, local: item.mapToItem(t, x, y) }
            }
        }
        if (!best) return null
        best.k = best.t.key
        best.p = best.t.posAt(best.local.x, best.local.y)
        return best
    }
    // The word at a place (a double click): up to the spaces and punctuation around it (QV4 has no \p{L})
    function word(hit) {
        const s = hit.t.plain(0, hit.t.size())
        const off = hit.t.dropCap && hit.t.block ? 1 : 0       // plain() gives the cap's letter first
        let i = hit.p + off, j = hit.p + off
        const w = ch => ch !== "" && !/[\s.,;:!?()\[\]{}"“”«»<>\/\\…–—]/.test(ch)
        if (!w(s.charAt(i)) && i > 0 && w(s.charAt(i - 1))) { i--; j-- }
        while (i > off && w(s.charAt(i - 1))) i--
        while (j < s.length && w(s.charAt(j))) j++
        if (j === i) j = Math.min(s.length, i + 1)
        select({ k: hit.k, p: i - off }, { k: hit.k, p: j - off })
    }
    Component.onDestruction: if (AppSelection.current === sel) AppSelection.current = null
}
