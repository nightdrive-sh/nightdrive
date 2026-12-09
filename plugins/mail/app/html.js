.pragma library

// A mail's HTML for Qt's rich text, and as plain text (#4712). Qt fetches an <img>'s src, a background="…" and CSS
// url(…) from the network, which tells the sender the message was opened; the README promises it doesn't happen.
// Regular expressions over the HTML were tricked (<&#105;mg …>, "src"=…, b&#97;ckground=…, U+0085 for a space, a tag
// that darkening put together after the cleaning) and one took seconds on a 20 kB message on the window's thread.
// So the HTML is read once, left to right, and written out anew: only the tags and attributes below, each value
// decoded and escaped again, text escaped, so Qt reads exactly what was kept, whatever the sender's HTML meant to a
// browser. Darkening is the same pass leaving the sender's colours out. Every step moves forward: linear in the size.
// Tested by html_test.py (Node, and Quickshell for its time).

// The tags kept: text, blocks, lists and tables, as Qt's rich text knows them. Any other goes, its text stays.
const KEEP = set("a abbr address b big blockquote body br caption center cite code col colgroup dd del dfn div dl dt em "
    + "font h1 h2 h3 h4 h5 h6 hr i ins kbd li nobr ol p pre q s samp small span strike strong sub sup table tbody td "
    + "tfoot th thead tr tt u ul var")
const VOID = set("br hr col")
// Tags whose content isn't the message's text: it goes with them, up to their end tag (none: only the tag goes)
const SKIP = set("script style head title textarea xmp iframe noembed noframes template svg math object")
// Attributes kept, on any kept tag; none of them loads anything (href only on a, where Qt doesn't fetch it)
const ATTRS = set("align valign width height dir colspan rowspan border cellpadding cellspacing bgcolor color face "
    + "size type start value nowrap style span")
// Taken out on the dark page, so the text takes the window's colours
const COLOURS = set("bgcolor color")
// CSS properties kept; a value with url(), an image or any function but a colour's never is
const CSS = set("color background background-color font font-family font-size font-style font-weight font-variant "
    + "text-decoration text-align text-indent text-transform vertical-align white-space line-height letter-spacing "
    + "word-spacing margin margin-top margin-right margin-bottom margin-left padding padding-top padding-right "
    + "padding-bottom padding-left border border-top border-right border-bottom border-left border-width border-style "
    + "border-color border-collapse border-spacing width height min-width max-width list-style-type display float")
const CSS_COLOURS = set("color background background-color")
// Block ends that are a paragraph's break in the text version
const BREAKS = set("p div tr h1 h2 h3 h4 h5 h6 li")

function set(words) { const s = Object.create(null); for (const w of words.split(" ")) s[w] = true; return s }

// &#228; &#xE4; &auml; → ä: every numbered character, and the named ones mail most often has
const ENTITIES = { nbsp: " ", amp: "&", lt: "<", gt: ">", quot: "\"", apos: "'", auml: "ä", Auml: "Ä",
    ouml: "ö", Ouml: "Ö", aring: "å", Aring: "Å", uuml: "ü", Uuml: "Ü", eacute: "é", Eacute: "É", egrave: "è", agrave: "à",
    aacute: "á", oacute: "ó", iacute: "í", uacute: "ú", ccedil: "ç", ntilde: "ñ", oslash: "ø", Oslash: "Ø", aelig: "æ",
    AElig: "Æ", szlig: "ß", euro: "€", pound: "£", copy: "©", reg: "®", trade: "™", hellip: "…", ndash: "–", mdash: "—",
    lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”", laquo: "«", raquo: "»", bull: "•", middot: "·", deg: "°", times: "×",
    shy: "", zwnj: "", zwj: "" }
function entity(e) {
    if (e[0] !== "#") return Object.prototype.hasOwnProperty.call(ENTITIES, e) ? ENTITIES[e] : undefined
    const n = e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)
    return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : undefined
}
const ENTITY = /&(#x[0-9a-f]+|#\d+|[a-z]+\d*);/gi
function decode(s) { return s.indexOf("&") < 0 ? s : s.replace(ENTITY, (m, e) => entity(e) ?? m) }

function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;")
}
// Text between tags as it was, its entities left for Qt to read, but a & that starts none and every < > escaped
function escText(s) {
    return s.replace(/&(?!(?:#x[0-9a-f]+|#\d+|[a-z][a-z0-9]*);)/gi, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
}

// HTML's whitespace (not U+0085 or other Unicode spaces: a browser doesn't split a tag at them either)
function space(c) { return c === 32 || c === 9 || c === 10 || c === 12 || c === 13 }
function letter(c) { return (c >= 65 && c <= 90) || (c >= 97 && c <= 122) }

// A style attribute's declarations that load nothing, as written out again; dark leaves colours out
function style(v, dark) {
    const css = decode(v).replace(/\/\*[\s\S]*?(\*\/|$)/g, "")
        // CSS's own escapes (\75 is u): read, so url( can't hide in them
        .replace(/\\([0-9a-f]{1,6})\s?/gi, (m, x) => { const n = parseInt(x, 16); return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : "" })
        .replace(/\\(.)/g, "$1")
    const out = []
    for (const d of css.split(";")) {
        const at = d.indexOf(":")
        if (at < 0) continue
        const prop = d.slice(0, at).trim().toLowerCase(), val = d.slice(at + 1).trim()
        if (!CSS[prop] || dark && CSS_COLOURS[prop] || val === "") continue
        // A colour's rgb()/hsl() is the only function kept: url(), image-set(), expression() and the like aren't
        if (/url|image|import|expression|[<>\\@]/i.test(val) || /\(/.test(val.replace(/\b(rgba?|hsla?)\(/gi, ""))) continue
        out.push(prop + ":" + val.replace(/"/g, "'"))
    }
    return out.join(";")
}

// The HTML read once, left to right. opts.text: the message as plain text (a line for <br>, a blank line after a
// paragraph); else safe HTML, and with opts.link (a colour) for the dark page: no sender's colours, links in it.
function walk(h, opts) {
    const r = { h: h, n: h.length, out: [], text: !!opts.text, dark: !opts.text && !!opts.link, link: opts.link,
                closed: Object.create(null) }
    let i = 0, from = 0         // from: where the text not yet written out starts (a < that starts no tag is in it)
    while (i < r.n) {
        const lt = h.indexOf("<", i)
        if (lt < 0) break
        const c = h.charCodeAt(lt + 1)
        // < followed by a letter, /, ! or ? is markup; any other < is text, written out with the text around it
        if (!letter(c) && c !== 47 && c !== 33 && c !== 63) { i = lt + 1; continue }
        if (lt > from) put(r, r.text ? decode(h.slice(from, lt)) : escText(h.slice(from, lt)))
        i = from = markup(r, lt)
    }
    if (r.n > from) put(r, r.text ? decode(h.slice(from)) : escText(h.slice(from)))
    return r.out.join("")
}

function put(r, s) { if (s) r.out.push(s) }

// The markup at i (a <): written out as kept, or not at all; returns where the text after it starts
function markup(r, i) {
    const h = r.h, n = r.n
    // <!-- comment -->, <!DOCTYPE …>, <![CDATA[…]]>, <?xml …?>: nothing shown
    if (h.startsWith("<!--", i)) {
        if (h.startsWith(">", i + 4)) return i + 5
        if (h.startsWith("->", i + 4)) return i + 6
        const e = h.indexOf("-->", i + 4)
        return e < 0 ? n : e + 3
    }
    const c = h.charCodeAt(i + 1)
    if (c === 33 || c === 63) {
        const e = h.indexOf(">", i + 2)
        return e < 0 ? n : e + 1
    }
    const closing = c === 47
    const s = closing ? i + 2 : i + 1
    if (!letter(h.charCodeAt(s))) {     // </ followed by no name: a comment to the next >, as a browser reads it
        const e = h.indexOf(">", s)
        return e < 0 ? n : e + 1
    }
    const t = tag(h, s)
    // A tag the message ends in before its > isn't one (as in a browser): nothing more to show
    if (!t) return n
    const name = t.name
    if (closing) {
        if (r.text) { if (BREAKS[name]) put(r, "\n\n") }
        else if (KEEP[name] && !VOID[name]) put(r, "</" + name + ">")
        return t.end
    }
    if (SKIP[name]) return skip(r, name, t.end)
    if (r.text) {
        if (name === "br") put(r, "\n")
        return t.end
    }
    if (name === "img") {
        // A picture's words stay, in brackets: what it said is still read, nothing is fetched
        const alt = t.attrs.find(a => a[0] === "alt")
        const words = alt ? decode(alt[1]).trim() : ""
        if (words) put(r, esc("[" + words + "]"))
        return t.end
    }
    if (KEEP[name]) put(r, open(name, t.attrs, r))
    return t.end
}

// A tag's name (from s, after < or </) and its attributes, as a browser reads them: name, name=value, name="value",
// name='value', where only HTML's own whitespace parts them. null when the message ends before its >.
function tag(h, s) {
    const n = h.length
    let j = s
    while (j < n && !space(h.charCodeAt(j)) && h[j] !== "/" && h[j] !== ">") j++
    const name = h.slice(s, j).toLowerCase()
    const attrs = []
    while (j < n) {
        while (j < n && (space(h.charCodeAt(j)) || h[j] === "/")) j++
        if (j >= n) return null
        if (h[j] === ">") return { name: name, attrs: attrs, end: j + 1 }
        const a = j
        j++                             // the first may be anything, even =
        while (j < n && !space(h.charCodeAt(j)) && h[j] !== "/" && h[j] !== ">" && h[j] !== "=") j++
        const an = h.slice(a, j).toLowerCase()
        let k = j
        while (k < n && space(h.charCodeAt(k))) k++
        let value = ""
        if (h[k] === "=") {
            k++
            while (k < n && space(h.charCodeAt(k))) k++
            const q = h[k]
            if (q === "\"" || q === "'") {
                const e = h.indexOf(q, k + 1)
                if (e < 0) return null
                value = h.slice(k + 1, e)
                j = e + 1
            } else {
                const v = k
                while (k < n && !space(h.charCodeAt(k)) && h[k] !== ">") k++
                value = h.slice(v, k)
                j = k
            }
        }
        attrs.push([an, value])
    }
    return null
}

// A SKIP tag's content goes up to its end tag; without one, only the tag goes. Its end tag, once not found, isn't
// looked for again (the next such tag is further on), so a message of <style><style>… stays linear.
function skip(r, name, at) {
    if (r.closed[name]) return at
    const re = new RegExp("</" + name + "(?![a-z0-9])", "gi")
    re.lastIndex = at
    const m = re.exec(r.h)
    if (!m) { r.closed[name] = true; return at }
    const e = r.h.indexOf(">", m.index)
    return e < 0 ? r.n : e + 1
}

// A kept tag written out: its allowed attributes, each value decoded and escaped again, the first of each name (as a
// browser takes it); a link on the dark page in the link colour
function open(name, attrs, r) {
    let out = "<" + name, css = null
    const seen = Object.create(null)
    for (const [an, value] of attrs) {
        if (seen[an]) continue
        seen[an] = true
        if (an === "style") { css = style(value, r.dark); continue }
        const ok = ATTRS[an] && !(r.dark && COLOURS[an]) || name === "a" && (an === "href" || an === "name")
        if (ok) out += " " + an + "=\"" + esc(decode(value)) + "\""
    }
    if (r.dark && name === "a") css = (css ? css + ";" : "") + "color:" + r.link
    if (css) out += " style=\"" + esc(css) + "\""
    return out + ">"
}

// Safe HTML for Qt's rich text; link: the dark page's link colour (the sender's colours go), "" for paper as sent
function clean(h, link) { return walk(h || "", { link: link || "" }) }

// Enough to read an HTML-only message as text
function text(h) {
    return walk(h || "", { text: true }).replace(/\n{3,}/g, "\n\n").trim()
}
