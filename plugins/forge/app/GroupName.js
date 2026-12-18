.pragma library

// The name Group… suggests for the prints marked (#5455): the beginning their names share, cut back to a whole word, and
// to before the last " – " in it, where a whole's name usually ends and the part's begins: "Alch Case 4x3 – lid, left"
// and "Alch Case 4x3 – base, right" give "Alch Case 4x3". Names with nothing in common give "", and the user types one.
function suggest(names) {
    if (!names.length) return ""
    let common = names[0]
    for (const n of names.slice(1)) {
        let i = 0
        while (i < common.length && i < n.length && common[i].toLowerCase() === n[i].toLowerCase()) i++
        common = common.slice(0, i)
    }
    // A word cut in its middle goes: "Alch Case 4x3 – ka" of "kansi" and "kahva"
    if (names.length > 1 && names.some(n => n.length > common.length && /\w/.test(n[common.length])) && /\w$/.test(common))
        common = common.replace(/\S+$/, "")
    // Past a dash or colon comes the part's own name
    const dash = common.search(/\s[–—-]\s[^–—-]*$|:\s[^:]*$/)
    if (dash > 0 && names.length > 1) common = common.slice(0, dash)
    return common.replace(/[\s,;:(–—-]+$/, "").trim()
}
