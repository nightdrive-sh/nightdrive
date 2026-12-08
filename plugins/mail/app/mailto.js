.pragma library

// mailto:a@b?cc=…&subject=…&body=… as the writing window's fields (RFC 6068, #4711). mailto_test.py runs it.

// Percent-decoded, never an error: links are written by hand, with "100%" as it is or "Hyv%E4" in Latin-1. A + is a +
// (a space is %20 here, unlike in a web form), as in user+tag@example.com.
function decode(s) {
    return s.replace(/(%[0-9a-f]{2})+/gi, run => {
        try { return decodeURIComponent(run) } catch (e) {
            return run.replace(/%(..)/g, (m, hex) => String.fromCharCode(parseInt(hex, 16)))
        }
    }).replace(/\r\n?/g, "\n")
}

function fields(url) {
    const s = url.replace(/^mailto:/i, ""), q = s.indexOf("?")
    const f = { to: decode(q < 0 ? s : s.slice(0, q)) }
    for (const kv of q < 0 ? [] : s.slice(q + 1).split("&")) {
        const i = kv.indexOf("="), k = kv.slice(0, i).toLowerCase()
        if (i <= 0 || ["to", "cc", "subject", "body"].indexOf(k) < 0) continue
        const v = decode(kv.slice(i + 1))
        f[k] = (k === "to" || k === "cc") && f[k] ? f[k] + ", " + v : v
    }
    return f
}
