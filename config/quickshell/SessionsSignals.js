.pragma library
// What the sessions bar sees change in the Claude Code sessions, as signals (#3757): session.started, session.waiting,
// session.done, session.ended, and the state session.status (config/signals/sessions.json). The same view as the bar's chips and sounds (Claude.seen:
// asking, done), so a rule fires when the bar would show it, with no look of its own. Pure, for the test
// (sessions_signals_test.py); SessionsSignals.qml sends what step() returns.

var GONE_AFTER = 10      // seconds a session must stay missing before it ended: one scan may miss every window (hyprctl)
var NEW_WITHIN = 300     // seconds: a session first seen older than this (the shell restarted, a bg session shown) didn't
                         // just start, and passes no session.started

// The Dashboard task in a session's name ("#3757 Signals…"): its number, or 0
function task(name) {
    var m = /#(\d+)/.exec(name || "")
    return m ? parseInt(m[1], 10) : 0
}

// Why it asks: the record's waitingFor names the tool for a permission; "input needed" is a question (AskUserQuestion),
// as SessionChip.permission tells them apart
function reason(s) {
    return !s.waitingFor || s.waitingFor === "input needed" ? "question" : "permission"
}

// What the bar's chip shows: asking (a question, a permission), done (✅), working, or waiting (its turn over)
function status(s) {
    return s.asking ? "asking" : s.done ? "done" : s.state === "working" ? "working" : "waiting"
}

// window: its terminal's address as hyprctl has it, the id Companion's page opens a session by (push, #4361); "" for a
// Tasks run. The bar's own has no 0x, and a run's is "task-ID" (Claude.qml): a push with either opened nothing (#5034)
function win(s) {
    var a = String(s.address || "").replace(/^0x/, "")
    return !a || a.indexOf("task-") === 0 ? "" : "0x" + a
}

function data(s) {
    return { id: s.id || "", name: s.name || "", task: task(s.name), dir: s.dir || "", window: win(s) }
}

// prev: address → { s, asking, done, missing } as step() last left it, or null on the first look (nothing is news
// then: the shell just started). seen: Claude.seen. now: epoch seconds.
// Returns { next, out: [[topic, data, key, kind], …] }, kind "state" for session.status, else "event".
// session.status passes on the first look too (the bus keeps a state's latest: `signals state` tells at once), as it
// changes, and once more as "ended", so a rule's --while on it doesn't hold for a session that's gone.
function step(prev, seen, now) {
    var next = {}, out = []
    var first = prev === null
    prev = prev || {}
    for (var i = 0; i < seen.length; i++) {
        var s = seen[i], was = prev[s.address]
        var key = s.id || s.address
        var asking = !!s.asking, done = !!s.done
        if (!was) {
            if (!first && now - (s.started || 0) <= NEW_WITHIN) out.push(["session.started", data(s), key, "event"])
        } else {
            // Its id comes with the record, a scan after its window: what was missing then is filled in now
            if (asking && !was.asking) {
                var d = data(s); d.reason = reason(s); d.what = s.waitingFor || ""
                out.push(["session.waiting", d, key, "event"])
            }
            if (done && !was.done) {
                var e = data(s); e.last = s.last || ""
                out.push(["session.done", e, key, "event"])
            }
        }
        var st = status(s)
        // Its key moved (the id came a look after the window, or /clear gave the same window a new one): the old
        // key's state ends, as the broker keys states by (topic, key) and would keep it for good (#4761), and the
        // new key gets the current status even when it didn't change
        var moved = was && was.key !== undefined && was.key !== key
        if (moved) {
            var o = data(was.s); o.status = "ended"
            out.push(["session.status", o, was.key, "state"])
        }
        if (!was || moved || was.status !== st) {
            var f = data(s); f.status = st
            out.push(["session.status", f, key, "state"])
        }
        next[s.address] = { s: s, key: key, asking: asking, done: done, status: st, missing: 0 }
    }
    for (var a in prev) {
        if (a in next) continue
        var p = prev[a]
        var since = p.missing || now
        if (now - since >= GONE_AFTER) {
            var k = p.key || p.s.id || a
            out.push(["session.ended", data(p.s), k, "event"])
            var g = data(p.s); g.status = "ended"
            out.push(["session.status", g, k, "state"])
        } else next[a] = { s: p.s, key: p.key, asking: p.asking, done: p.done, status: p.status, missing: since }
    }
    return { next: next, out: out }
}
