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
