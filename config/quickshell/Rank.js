.pragma library

// How well a search's words fit a name: the launcher's ranking (LauncherSearch.qml), and Settings' search (config/settings),
// so the same words find the same setting in both.

// Lower case without diacritics: "keittio" finds Keittiö, "ylavalo" Ylävalo
function fold(s) { return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }

// 0 = the whole name, 0.5 = starts with query, 1 = word start, 2 = contains, -1 = no match (q folded). The whole name
// first: "code" puts Code before Code - OSS, whatever their order in the list.
function score(text, q) {
    const t = fold(text)
    if (t === q) return 0
    if (t.startsWith(q)) return 0.5
    if (t.split(/[\s\-_.\/]+/).some(w => w.startsWith(q))) return 1
    if (t.includes(q)) return 2
    return -1
}

// The last tier: q's letters in order, but not just anywhere (that would match nearly everything). Each letter is at a
// word start, right after the previous match, or a letter or two after it in the same word: "vsc" → Visual Studio
// Code, "kattovlo" → Kattovalo. Both folded.
function fuzzy(t, q) {
    const start = i => i === 0 || /[\s\-_.\/›:]/.test(t[i - 1])
    const from = (qi, ti) => {        // q[qi..] matches from t[ti..]; prev match at ti - 1
        if (qi === q.length) return true
        for (let i = ti; i < t.length; i++) {
            if (t[i] !== q[qi]) continue
            const gap = i - ti
            const ok = qi === 0 ? start(i) : gap === 0 || start(i) || (gap <= 2 && !/[\s\-_.\/›:]/.test(t.slice(ti, i)))
            if (ok && from(qi + 1, i + 1)) return true
        }
        return false
    }
    return q.length >= 2 && from(0, 0)
}

// A name with its search words (extra) for the folded query fq: score()'s, then 3 = in the words, 4 = every word typed
// hits the name or the words ("olohuone kattovalo": the room is in extra, the name in text), 5 = the same with typos and
// shortcuts, each word fuzzy ("olohuone kattovlo"), only with fuzzyOk; -1 = no match
function tier(text, extra, fq, fuzzyOk) {
    const s = score(text, fq)
    if (s >= 0) return s
    const more = extra ? fold(extra) : ""
    if (more.includes(fq)) return 3
    const words = fq.split(/\s+/).filter(w => w !== "")
    if (words.length > 1) {
        const hay = fold(text) + " " + more
        if (words.every(w => hay.includes(w))) return 4
        if (fuzzyOk && words.every(w => hay.includes(w) || fuzzy(hay, w))) return 5
    }
    return fuzzyOk && words.length === 1 && fuzzy(fold(text), fq) ? 5 : -1
}
