.pragma library

// A channel's name from what was typed in Find a channel (#5197): the search's word, as a channel to join or start.
// With or without its #; ## (an unofficial channel on Libera) and & kept as typed. IRC's names have no spaces or
// commas (a comma separates channels in a JOIN): those become hyphens, and why says so. Libera's CHANNELLEN is 50.
const LONGEST = 50

// → null (nothing typed that could be a name) or { name, why } (why: what was changed, or why there is no name)
function parse(text) {
    const t = text.trim().replace(/[\x00-\x1f\x7f]/g, "")
    if (!t || /^[#&]+$/.test(t)) return null
    let name = /^[#&]/.test(t) ? t : "#" + t
    let why = ""
    if (/[\s,]/.test(name)) {
        name = name.replace(/[\s,]+/g, "-")
        why = "A channel's name has no spaces or commas"
    }
    if (name.length > LONGEST) return { name: "", why: "A channel's name is at most " + LONGEST + " characters" }
    return { name: name, why: why }
}
