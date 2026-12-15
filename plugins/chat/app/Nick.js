.pragma library
// A person's colour (#5147): the same for a name everywhere, so a channel's runs are told apart at a glance without
// avatars. Soft hues at one lightness, readable on the window's dark ground.
function color(nick) {
    let h = 0
    for (let i = 0; i < nick.length; i++) h = (h * 31 + nick.charCodeAt(i)) % 360
    return Qt.hsla(h / 360, 0.5, 0.72, 1)
}

// Whether a line names the user (a mention). Not \b: a nickname may end in - or hold [ ], which aren't word
// characters, so "jari-: hi" missed jari- (#5147's review). Case doesn't matter, as nicknames' doesn't.
function names(text, me) {
    if (!me) return false
    const nick = me.replace(/[^\w]/g, "\\$&")
    return new RegExp("(^|[^\\w\\[\\]\\-])" + nick + "(?![\\w\\[\\]\\-])", "i").test(text)
}

// A person's mark's letters (Jari, #5206): two, as one letter mixed people up. The first letters of two words, where a
// name has them (JamesCalligeros → JC, juniper_k → JK: IRC's separators and a capital inside split it), else its first
// two (jvoisin → JV). A bridge's tag at the end ([m], Matrix's) and IRC's own characters are no part of it; Ä stays Ä.
function initials(nick) {
    const name = nick.replace(/[\[{(][^\]})]*[\]})]$/, "") || nick      // [m] goes; [Ärrä] alone stays
    const words = []
    let word = ""
    for (let i = 0; i < name.length; i++) {
        const ch = name.charAt(i)
        const letter = ch.toLowerCase() !== ch.toUpperCase()
        if (!letter && !/[0-9]/.test(ch)) {            // a separator: _ - | ^ ` . [ ] { } \
            if (word) words.push(word)
            word = ""
            continue
        }
        // camelCase: a capital after a small letter starts a word
        const prev = word.charAt(word.length - 1)
        if (word && letter && ch !== ch.toLowerCase() && prev !== prev.toUpperCase()) {
            words.push(word)
            word = ""
        }
        word += ch
    }
    if (word) words.push(word)
    const marks = words.length >= 2 ? words[0].charAt(0) + words[1].charAt(0) : words.length ? words[0].slice(0, 2) : nick.charAt(0)
    return (marks || "?").toUpperCase()
}
