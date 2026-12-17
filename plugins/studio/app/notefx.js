.pragma library
// Effects on some of a track's notes (#5367): notes picked in the roll get a chain of effects of their own, which only
// they go through, before the track's own effects (the engine: engine/src/note_fx.rs). The notes that share one effect
// are a group, and the group is the effect: its tile on each note has the group's letter in its colour, and its chain is
// edited on a tab of the bottom panel of its own, as the track's Effects page.
//
// A track keeps, besides its notes:
//   noteFx: [{ id, key, effects }]   each group, its id unique on the track (never 0), a key of its own that no other
//                                     group anywhere has (a paste tells by it the same group from one given its
//                                     number since), and its chain as a track's `effects`
// and each note of a group has `fx`, the group's id. The keys are left out when a track has none, so a song without
// them is written as one from before them. A group no note uses goes (settle), so deleting a group's last note takes
// its effect along, and Undo brings both back. Pure functions, each returning a new track; notefx_test.py runs them in
// node.

function groups(track) { return track && track.noteFx ? track.noteFx : [] }

function byId(track, id) {
    var g = groups(track)
    for (var i = 0; i < g.length; i++) if (g[i].id === id) return g[i]
    return null
}

function nextId(track, taken) {
    var id = 1, g = groups(track)
    for (var i = 0; i < g.length; i++) id = Math.max(id, g[i].id + 1)
    if (taken) for (var k in taken) id = Math.max(id, Number(k) + 1)
    return id
}

// The group's letter on its tile: A to Z, then A2 … Z2 and on
function letter(id) {
    var n = Math.max(1, id) - 1
    return String.fromCharCode(65 + n % 26) + (n >= 26 ? String(Math.floor(n / 26) + 1) : "")
}

// The indices of the notes of group id
function notesOf(notes, id) {
    var out = []
    for (var i = 0; i < notes.length; i++) if (notes[i].fx === id) out.push(i)
    return out
}

// The one group every note at idx is in, or 0 (none, or several)
function common(notes, idx) {
    var id = 0
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]]
        if (!n || !n.fx || (id && n.fx !== id)) return 0
        id = n.fx
    }
    return id
}

// The track with these groups, the key left out when there are none
function withGroups(track, list) {
    var t = Object.assign({}, track)
    if (list.length) t.noteFx = list
    else delete t.noteFx
    return t
}

// The notes, each with its group or none (id 0)
function retag(notes, idx, id) {
    var at = {}
    for (var j = 0; j < idx.length; j++) at[idx[j]] = true
    return notes.map(function (n, i) {
        if (!at[i]) return n
        var m = Object.assign({}, n)
        if (id) m.fx = id
        else delete m.fx
        return m
    })
}

// What a song's notes say against its groups: a group no note uses goes, a note naming a group the track hasn't is
// given it from `carry` (the groups a paste brought along, by id: notes cut and pasted back keep their effect), or else
// loses its `fx`. The same track when nothing changes, so an edit without notes' effects costs nothing more.
function settle(track, carry) {
    var have = {}, used = {}, list = groups(track)
    for (var i = 0; i < list.length; i++) have[list[i].id] = true
    var notes = track.notes || [], stray = false, add = []
    for (i = 0; i < notes.length; i++) {
        var id = notes[i].fx
        if (!id) continue
        if (!have[id] && carry && carry[id]) {
            add.push(JSON.parse(JSON.stringify(carry[id])))
            have[id] = true
        }
        if (have[id]) used[id] = true
        else stray = true
    }
    var keep = list.filter(function (g) { return used[g.id] })
    if (!stray && !add.length && keep.length === list.length) return track
    var t = withGroups(track, keep.concat(add))
    if (stray) t.notes = notes.map(function (n) {
        if (!n.fx || have[n.fx]) return n
        var m = Object.assign({}, n)
        delete m.fx
        return m
    })
    return t
}

// A group's key: the time and a random part, unlike any other's
function newKey() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 8) }

// The notes at idx given a new group of their own, with `effects` as its chain (one effect, or none yet): each leaves
// the group it was in, which goes if no note is left in it. { track, id }
function make(track, idx, effects) {
    var id = nextId(track)
    var t = withGroups(track, groups(track).concat([{ id: id, key: newKey(), effects: effects || [] }]))
    t.notes = retag(track.notes || [], idx, id)
    return { track: settle(t), id: id }
}

// Group id's effect taken off its notes: they are the track's as before, the group gone
function remove(track, id) {
    var t = Object.assign({}, track)
    t.notes = retag(track.notes || [], notesOf(track.notes || [], id), 0)
    return settle(t)
}

// Group id's chain replaced
function setEffects(track, id, effects) {
    return withGroups(track, groups(track).map(function (g) {
        return g.id === id ? Object.assign({}, g, { effects: effects }) : g
    }))
}

// The groups the notes at idx are in, by id, as the clipboard keeps them (copies of their own)
function used(track, notes, idx) {
    var out = {}
    for (var j = 0; j < idx.length; j++) {
        var n = notes[idx[j]], g = n && n.fx ? byId(track, n.fx) : null
        if (g) out[g.id] = JSON.parse(JSON.stringify(g))
    }
    return out
}

// The clipboard's notes and groups for pasting onto `track`. A group the track has (the same key: a copy on the track
// it came from) is shared, so a copy of a note has its note's effect; one the track lacks keeps its number, and settle
// adds it; one whose number the track gives another group (one made since, another song's, another track's) gets a new
// number there, so the notes don't join a group that only has the same number. { clip, carry }
function forPaste(clip, carry, track) {
    if (!carry || !track) return { clip: clip, carry: carry || {} }
    var map = {}, out = {}, taken = {}, k
    for (k in carry) {
        var g = byId(track, Number(k))
        if (g && !(g.key && g.key === carry[k].key)) continue
        map[k] = Number(k)
        taken[k] = true
    }
    for (k in carry) {
        if (map[k] === undefined) {
            map[k] = nextId(track, taken)
            taken[map[k]] = true
        }
        out[map[k]] = Object.assign({}, carry[k], { id: map[k] })
    }
    return {
        clip: clip.map(function (n) { return n.fx && map[n.fx] ? Object.assign({}, n, { fx: map[n.fx] }) : n }),
        carry: out
    }
}

// The group's name on its tab: its effects' names (names(type) gives one), or that it has none yet
function label(g, names) {
    var on = (g && g.effects ? g.effects : []).map(function (e) { return names(e.type) || e.type })
    return on.length ? on.join(" · ") : "No effects yet"
}
