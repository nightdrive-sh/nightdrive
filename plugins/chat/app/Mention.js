.pragma library
// @ + a name's start in the field (#5226): people are used to @mentions, but IRC's way is "nick: " at a line's start
// and the bare nick elsewhere (an @ before a name reads as an operator's mark). So @ offers the channel's people, a
// pick writes it IRC's way, and an "@nick" typed by hand is sent so too. An @ not before someone here (an e-mail
// address, "@home") stays as it is.

// IRC's nickname characters (RFC 2812: letters, digits and [ ] \ ` _ ^ { | } -), and any letter: a network that
// takes UTF-8 names has [Ärrä]
const NICK_CHAR = /[A-Za-z0-9_\-\[\]\\`^{|}]/

function nickChar(ch) { return ch !== "" && (NICK_CHAR.test(ch) || ch.toLowerCase() !== ch.toUpperCase()) }
// The @ at i starts a mention only at a line's start, after a space or an opening bracket or quote: a@b is an address,
// and an @ after / . or : is a link's (mastodon.social/@jari) or a handle's
function opens(text, i) { return text.charAt(i) === "@" && (i === 0 || /[\s(\[{"'<]/.test(text.charAt(i - 1))) }
function lineStart(text, i) { return i === 0 || text.charAt(i - 1) === "\n" }

// The @ being typed at the cursor → { start (the @'s place), prefix (what follows it) }, or null
function query(text, cursor) {
    let j = cursor
    while (j > 0 && nickChar(text.charAt(j - 1))) j--
    if (j === 0 || !opens(text, j - 1)) return null
    return { start: j - 1, prefix: text.slice(j, cursor) }
}

// people [{ nick, here, self }], spoke { nick in lower case: ms } (People.lastSpoken), me → the names offered for a
// prefix: those here first, then whoever spoke last, then by name; not one's own; at most max
function candidates(people, prefix, spoke, me, max) {
    const p = (prefix || "").toLowerCase(), mine = (me || "").toLowerCase()
    const last = n => (spoke || {})[n.toLowerCase()] || 0
    const out = (people || []).filter(x => !x.self && x.nick.toLowerCase() !== mine && x.nick.toLowerCase().startsWith(p))
    out.sort((a, b) => (b.here !== false) - (a.here !== false) || last(b.nick) - last(a.nick)
                       || (a.nick.toLowerCase() < b.nick.toLowerCase() ? -1 : a.nick.toLowerCase() > b.nick.toLowerCase() ? 1 : 0))
    return out.slice(0, max || 6).map(x => x.nick)
}

// A pick: the @ and the prefix (start to cursor) become "nick: " at a line's start, "nick " elsewhere (no space where
// one or a mark follows: "@ja, ok" gives "jari, ok") → { text, cursor }
function pick(text, start, cursor, nick) {
    // The word's end past the cursor goes too: "@ja|xx" picked is the name, not the name and "xx"
    let end = cursor
    while (nickChar(text.charAt(end))) end++
    const rest = text.slice(end)
    const space = /^[\s:,.!?;)]/.test(rest) ? "" : " "
    const put = nick + (lineStart(text, start) && !/^[:,]/.test(rest) ? ":" : "") + space
    return { text: text.slice(0, start) + put + rest, cursor: start + put.length }
}

// The line sent: each "@nick" of someone in nicks (case aside, the longest name that fits, written as they write it)
// loses its @, and at a line's start, before a space or the end, gains IRC's ":". Anything else stays.
function rewrite(text, nicks) {
    const names = (nicks || []).slice().sort((a, b) => b.length - a.length)
    let out = "", i = 0
    while (i < text.length) {
        if (!opens(text, i)) { out += text.charAt(i++); continue }
        const after = text.slice(i + 1)
        // Not before another @: @jari@mastodon.social is a handle elsewhere
        const nick = names.find(n => after.slice(0, n.length).toLowerCase() === n.toLowerCase() && !nickChar(after.charAt(n.length))
                                     && after.charAt(n.length) !== "@")
        if (!nick) { out += text.charAt(i++); continue }
        const next = after.charAt(nick.length)
        out += nick + (lineStart(text, i) && (next === "" || /\s/.test(next)) ? ":" : "")
        i += 1 + nick.length
    }
    return out
}

// Mention from a name's menu (#5227): "nick: " goes at the field's start, before whatever is written there already,
// and the cursor at the end, after all of it, ready to type on. Already addressed to them ("nick: ", "nick, "), the
// text stays as it is. → { text, cursor }
function address(text, nick) {
    const t = text || ""
    const head = t.slice(0, nick.length + 1).toLowerCase()
    const out = head === nick.toLowerCase() + ":" || head === nick.toLowerCase() + "," ? t : nick + ": " + t.replace(/^\s+/, "")
    return { text: out, cursor: out.length }
}
