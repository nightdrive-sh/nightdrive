.pragma library
// The sessions after a scan that couldn't read them all (#5966), for the bottom bar (Claude.qml) and Tasks' window
// (Reads.qml, by a link). When Tasks doesn't answer, claude-sessions prints the windows' rows alone and exits with an
// error: taken as they came, every run's chip, PM's name and project icon went until the next good scan. As Companion's
// lib/sessionscan.py keeps them.

var FROM_TASKS = ["pmName", "projectIcon", "projectColor"]     // what a window's row has from Tasks' answer

// A window's session as it was: by its id (also when it was a run then), or by its process after /clear gave it a new id
function before(was, row) {
    return was.find(function (w) { return !!row.id && w.id === row.id })
        || was.find(function (w) { return !!row.address && w.address === row.address && w.pid === row.pid })
}

// was: the rows known; text and code: the scan's output and exit code. The rows to show, or null for no answer at all,
// which says nothing of the sessions. A run that has ended stays until a scan that read them all.
function after(was, text, code) {
    var rows
    try { rows = JSON.parse(text) } catch (e) { return null }
    if (!Array.isArray(rows)) return null
    if (code === 0) return rows
    var windows = rows.map(function (r) {
        var old = before(was, r), out = Object.assign({}, r)
        if (old) FROM_TASKS.forEach(function (k) { if (!out[k] && old[k]) out[k] = old[k] })
        return out
    })
    return windows.concat(was.filter(function (w) {
        return !w.address && !rows.some(function (r) { return r.id === w.id })
    }))
}
