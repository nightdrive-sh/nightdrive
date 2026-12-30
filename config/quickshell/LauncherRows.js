.pragma library

// The launcher's rows told apart by what they are, not by their place in the list (LauncherRows.qml, #6380): each row's
// key, whether two rows say the same, and where the selection goes when its row is gone. Plain functions, tested by
// launcher_rows_test.py.

// What a row is, as text. A row with an id of its own (an app's, a lamp's, a setting's key) is that whatever its name says
// now: two lamps named alike are two, and Enter mustn't go to the other one. The rest are told apart by where they lead
// or what they choose and their name, as several may share one. A new kind of row whose names may be alike needs one of
// these fields.
function ident(r) {
    const id = [r.entry && r.entry.id, r.ent && r.ent.id, r.dev && r.dev.mac, r.key, r.id, r.address, r.uri, r.trigger, r.roomId,
                r.uid && [r.calendar, r.uid, r.day].join("/")].find(has)
    if (id !== undefined) return r.kind + ":" + id
    return [r.kind].concat([r.output, r.host, r.ip, r.path, r.target, r.place, r.ssid, r.min, r.value].filter(has), [r.name]).join(":")
}
function has(v) { return v !== undefined && v !== null && v !== "" && typeof v !== "object" }

// The rows with a `rowKey` on each, no two alike (ScriptModel's objectProp asks that). It is hidden from a row's own
// keys, so what lists or copies them (rows() over IPC, a search's Object.assign) doesn't see it. A row object that is
// in the list twice is copied, as it can hold only one key.
function keyed(rows) {
    const seen = {}
    return rows.map(r => {
        const id = ident(r), n = seen[id] || 0
        seen[id] = n + 1
        const key = n === 0 ? id : id + "#" + n
        if (n > 0 && r.rowKey !== undefined && r.rowKey !== key) r = Object.assign({}, r)
        if (r.rowKey !== key) Object.defineProperty(r, "rowKey", { value: key, writable: true, configurable: true })
        return r
    })
}

function plain(v) {
    if (v === null || typeof v !== "object") return false
    return Array.isArray(v) || Object.getPrototypeOf(v) === Object.prototype
}
// The same content. Anything but plain values, lists and objects (a DesktopEntry) only when it is the very same one:
// Quickshell makes a new entry for an app on a rescan, and the old one is about to go.
function same(a, b) {
    if (a === b) return true
    if (!plain(a) || !plain(b) || Array.isArray(a) !== Array.isArray(b)) return false
    const keys = Object.keys(a)
    if (keys.length !== Object.keys(b).length) return false
    return keys.every(k => Object.prototype.hasOwnProperty.call(b, k) && same(a[k], b[k]))
}
function sameList(a, b) { return a.length === b.length && a.every((r, i) => same(r, b[i])) }

function byKey(rows) {
    const at = {}
    rows.forEach((r, i) => at[r.rowKey] = i)
    return at
}

// `next` with the old row objects wherever they say the same, so the list draws nothing anew for them
function reuse(old, next) {
    const at = byKey(old)
    return next.map(r => {
        const i = at[r.rowKey]
        return i !== undefined && same(old[i], r) ? old[i] : r
    })
}

// Where old row i is among the new ones (`at`: byKey of them); gone, the row nearest to where it was: the one that took
// its place, else the next one that stayed. count: how many new rows there are
function place(old, i, at, count) {
    if (!old[i]) return 0
    if (at[old[i].rowKey] !== undefined) return at[old[i].rowKey]
    let p = i - 1
    while (p >= 0 && at[old[p].rowKey] === undefined) p--
    const before = p < 0 ? -1 : at[old[p].rowKey]
    let to = before + (i - p)
    let n = i + 1
    while (n < old.length && at[old[n].rowKey] === undefined) n++
    const after = n < old.length ? at[old[n].rowKey] : -1
    if (after > before) to = Math.min(to, after)
    return Math.max(0, Math.min(to, count - 1))
}
