// The notifications' list over Quickshell's crash or restart (#5950): what Notifs.qml writes to a file and reads back.
// Tests: notif_keep_test.py.
.pragma library

// session: Hyprland's instance. The runtime dir can outlive a login (linger, an ssh session), and the next login starts
// with an empty list as before. risk: the rows are being read back or drawn right now
function pack(session, rows, risk) { return JSON.stringify({ session: session, risk: !!risk, rows: rows }) }

// The rows as the new Quickshell can show them, [] for another session's, or a file that is broken or not there
function unpack(text, session, now, crashed) {
    let d
    try { d = JSON.parse(text) } catch (e) { return [] }
    if (!d || d.session !== session || !Array.isArray(d.rows)) return []
    if (crashed && d.risk) return []          // one of them may be what crashed it
    return d.rows.filter(r => r && typeof r === "object" && r.uid > 0 && !(r.expires && r.expires <= now)).map(r => {
        const row = Object.assign({}, r)
        // The new server counts its ids from 1 again: the next notification would take an old row for its earlier self
        row.nid = 0
        // A picture sent as pixels lived in the old process; one from a file or an icon's name is still there
        if (/^image:\/\/(?!icon\/)/.test(row.image || "")) { row.image = ""; row.preview = false }
        if (/^image:\/\/(?!icon\/)/.test(row.icon || "")) row.icon = ""
        return row
    })
}

function lastUid(rows) { return rows.reduce((m, r) => Math.max(m, r.uid), 0) }
