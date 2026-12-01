.pragma library

// A newsletter's Unsubscribe in the reading bar (#4111). links are lib/unsubscribe.py's, by message id
// ({ url, kind: "web"|"mail", from }), read by Thread.qml for the whole thread; messages are the thread's, oldest first.

// The thread's link: its newest message's that has one, as a newsletter's latest issue says where to stop it now.
// A draft is the user's own and has none to offer.
function pick(messages, links) {
    for (let i = (messages || []).length - 1; i >= 0; i--) {
        const m = messages[i]
        if (m && !m.draft && links && links[m.id]) return links[m.id]
    }
    return null
}

function host(url) { const m = /^https?:\/\/([^\/?#:]+)/i.exec(url); return m ? m[1] : url }

// Where the button goes, as the sender wrote it: a web link's site, or the address a mailto: one writes to
function where(link) {
    if (!link) return ""
    return link.kind === "web" ? "opens " + host(link.url) + " in the browser"
                               : "writes to " + link.url.replace(/^mailto:/i, "").split("?")[0]
}

// The bar's button (Thread.qml's actions), or none when the thread has no link
function action(link) {
    if (!link) return []
    return [{ id: "unsubscribe", icon: "mail-x", text: "Unsubscribe", tip: "Unsubscribe: " + where(link) }]
}
