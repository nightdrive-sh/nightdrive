.pragma library

// Companion's page imports this file as it is (config/companion/lib/sharedjs.py, #4198): plain JavaScript, no QML.
// What Tasks shows of a task's Claude session, and which tasks a view has. Pure functions over cli.py's rows
// (list --json: number, parent, session, last), its runs (runs --json: the turns run inside Tasks, runs.py) and
// claude-sessions' (id, status, waitingFor, last, address: a terminal that shows the session).

// The session's state: "" (none), working (a turn runs, here or in a terminal), asking, permission, replied (it ended
// its turn: your move), done (its last line is the ✅ the task's prompt asks for), failed (the turn broke off),
// stopped (Stop ended it), closed (nothing runs: the conversation stays, Continue goes on with it), ready (Claude
// said it is done, tasks_done: it waits for your Done, #4054; a session that works or asks again shows that instead),
// land (its worktree's branch has commits waiting to land, cli.py's to_land, #4066: the run ended without asking,
// and the row and page have Try and Land; landed, it is ready). landWord: the Land button's word, "Land in dev"
// uncommitted (#4303): Claude said it is done (ready, or its ✅) in the project's own folder, no worktree, and files it
// wrote there wait for a commit (cli.py's uncommitted, {count, folder, files}): it waits for the user, not Ready
// plan (#4121, lib/plan.py): Claude's done on a task with open tasks inside, a plan for the user's Accept plan; effort:
// a plan accepted, waiting for its tasks inside, its state their progress (0/8) instead of Finished; so is a run that
// ended (Finished, Your turn) with open tasks inside its task (#4932). counts:
// innerCounts(), st.inner its own {done, total}; a ready one whose tasks inside are all done says All 8 done.
// waits (#4369, lib/waits_for.py): ready, but its check needs other tasks done first (task.waits_for, the open ones):
// "Waiting for #N" where Review was, out of Needs you; Ready again once they are done (the row's list empties)
// now (cli.py's "YYYY-MM-DDTHH:MM", optional): a task whose due is ahead and that would wait for the user gets
// st.heldUntil, its due's words ("at 18:00", "tomorrow"), which its label says in place of its state (#4487)
function state(task, sessions, runs, counts, now) {
    const st = sessionState(task, sessions, runs)
    const idle = !task.done && !st.running && ["working", "asking", "permission"].indexOf(st.kind) < 0
    if (counts && counts[task.id]) st.inner = counts[task.id]
    if (idle && task.to_land) { st.kind = "land"; st.landWord = task.land_word || "Land" }
    else if (idle && task.uncommitted && (task.ready || st.kind === "done")) { st.kind = "uncommitted"; st.uncommitted = task.uncommitted }
    else if (idle && task.ready && waitsFor(task).length) { st.kind = "waits"; st.waitsFor = waitsFor(task) }
    else if (idle && task.ready) st.kind = "ready"
    else if (idle && task.plan_ready) st.kind = "plan"
    // Only what said its piece (Finished, a closed session, none): a reply or a broken turn still shows as such
    else if (idle && task.accepted && ["done", "closed", ""].indexOf(st.kind) >= 0) st.kind = "effort"
    // A run that ended with open tasks inside waits for them as an effort (#4932: review runs' findings sat in Needs you
    // with nothing to do); its reply stays on the page, and the last one's done puts it in Review (inner_done.review)
    else if (idle && innerLeft(st) && ["done", "replied"].indexOf(st.kind) >= 0) st.kind = "effort"
    if (held(task, st, now)) st.heldUntil = dueWords(task)
    return st
}

// Its tasks inside aren't all done yet (st.inner: innerCounts' {done, total})
function innerLeft(st) { return !!st.inner && st.inner.done < st.inner.total }

// Declared above the functions that use them: QML's JS engine warns of a use before the declaration (#5257)
// The kinds held() holds back while a due is ahead
const HELD = ["ready", "land", "plan", "uncommitted"]

// Waits for the user, but not yet (#4487: #4466 waited in Needs you all day for a print at home at 18): Ready, a
// branch to land, a plan, uncommitted files or a session's waiting, with a due ahead (Later, or a time set). It comes
// to Needs you as its due does, with the due's notification (due.py). A question is never held: a run waits on it
function held(task, st, now) {
    if (task.done || st.kind === "asking" || st.kind === "permission") return false
    const waits = !!task.waiting || HELD.indexOf(st.kind) >= 0
    return waits && later(task, now)
}

// The due as "Needs you …" ends: "at 18:00" today, else its label ("tomorrow 18:00", "Fri 11.12.")
function dueWords(task) {
    const label = task.due_label || ""
    if (/^Today \d/.test(label)) return "at " + label.slice(6)
    if (/^Today$/.test(label)) return "today"
    return /^Tomorrow/.test(label) ? "t" + label.slice(1) : label
}

// A task whose start was just pressed (TaskRuns.pending, #4356): working at once, until the runs' read says so itself
// or the start fails. Its own state when that already runs (a reply's turn, a question's card).
function pending(st, p) {
    if (!p || st.running) return st
    return { kind: "working", address: st.address || "", last: st.last || "", running: true, queued: 0, ask: null,
             since: p.at, inner: st.inner, pending: true }
}

// The open tasks it waits for (#4369): cli.py's waits_for, [] for none or a row of an older cli.py
function waitsFor(task) { return task && !task.done && Array.isArray(task.waits_for) ? task.waits_for : [] }

// The Land buttons of a task whose branch waits (#4212): one per repo whose branch waits ({repo, land_word, to_land}),
// cli.py's lands; a row without them (an older cli.py, Companion's) gets one from to_land and land_word
function lands(task) {
    if (task.lands && task.lands.length) return task.lands
    return task.to_land ? [{ repo: "", land_word: task.land_word || "Land", to_land: task.to_land }] : []
}

// Its conversation can grow now (#4769): a turn runs, or it waits for an answer. A page reads the thread every 3 s only
// then, not for every task that once had a session: a read is a python3 process and two JSON.stringify of the whole
// thread on the window's thread. The read as it turns false (PageReads) takes the turn's last lines
function threadLive(st) {
    return !!st && (!!st.running || st.kind === "working" || st.kind === "asking" || st.kind === "permission")
}

// A turn's last line and end, as one string: a change says the thread has grown, also when no read saw it working
function turnMark(st) { return st ? (st.last || "") + "\n" + (st.ended || 0) : "" }

function sessionState(task, sessions, runs) {
    if (!task.session) return { kind: "", address: "", last: "", running: false }
    const run = (runs || {})[task.session]
    // A run's row at work or asking when its turn has ended is an old one, kept while the sessions' scan fails (#5966,
    // SessionsKept.js): the runs' own read is newer
    const live = sessions.find(s => s.id === task.session
                                    && !(!s.address && run && !run.running && (s.status === "busy" || s.status === "waiting")))
    const last0 = task.last || ""
    // A turn running here: working, or waiting for Allow or Deny (run.ask: permit.py's question), or for the
    // answer to a question with choices (AskUserQuestion: asking, as a terminal session's)
    if (run && run.running)
        return { kind: !run.ask ? "working" : run.ask.tool === "AskUserQuestion" ? "asking" : "permission", address: live ? live.address : "", last: last0,
                 running: true, queued: run.queued, ask: run.ask || null, since: run.started || 0 }
    if (!live) {
        const kind = /^✅/.test(last0) ? "done" : !run ? "closed" : run.status === "error" ? "failed"
                   : run.status === "cancelled" ? "stopped" : run.status === "done" ? "replied" : "closed"
        // ended: when its last turn ended (ms; 0 when not known: a terminal's session that has closed), for seen()
        // background: what Claude, between turns, still runs for it (a local server it started, #4009)
        return { kind: kind, address: "", last: kind === "failed" && run.message ? run.message : last0, running: false,
                 ended: run && run.at || 0, background: run && run.background || [] }
    }
    const last = live.last || task.last || ""
    let kind = "replied", since = 0
    // since: when it started working (claude-sessions' since is the status's change, in s), for Running's duration
    if (live.status === "busy") { kind = "working"; since = (live.since || 0) * 1000 }
    else if (live.status === "waiting") kind = live.waitingFor && live.waitingFor !== "input needed" ? "permission" : "asking"
    else if (/^✅/.test(last)) kind = "done"
    // A terminal's session ended its turn as its status last changed (claude-sessions' since, s)
    return { kind: kind, address: live.address, last: last, running: false, since: since,
             ended: kind === "working" ? 0 : (live.since || 0) * 1000 }
}

// A session outside Tasks that works on the task (cli.py's outside: a terminal's that set why it waits, added to its
// note or marked it done, lib/outside.py, #3994), by claude-sessions' row of its id: null when the task has none.
// kind: working, waiting (it asks you, or ended its turn: your move) or ended (no row: its terminal has closed);
// address: the window that shows it ("" for none), name: the session's name now, else the one kept
const OUTSIDE = { working: "Working", waiting: "Waits for you", ended: "Ended" }
function outside(task, sessions) {
    const o = task && task.outside
    if (!o || !o.id) return null
    const live = (sessions || []).find(s => s.id === o.id)
    const kind = !live ? "ended" : live.status === "busy" ? "working" : "waiting"
    return { id: o.id, name: (live && live.name) || o.name || "", kind: kind, address: live ? live.address || "" : "",
             label: OUTSIDE[kind] }
}

const LABELS = { working: "Working", asking: "Asks you", permission: "Wants permission", replied: "Your turn",
                 done: "Finished", ready: "Review", land: "Land?", uncommitted: "Uncommitted", failed: "Didn't finish", stopped: "Stopped", closed: "Session closed",
                 plan: "Plan ready", effort: "", waits: "Waiting for", "": "" }
function label(kind) { return LABELS[kind] || "" }
// The state's word: land's is its button's, "Land in dev?" (#4066); an effort's its progress, and Ready once its tasks
// inside are all done says so (#4121)
function stateLabel(st, kind) {
    const n = st.inner
    if (st.heldUntil) return "Needs you " + st.heldUntil
    if (kind === "effort" && n) return n.done + "/" + n.total
    if (kind === "waits" && st.waitsFor) return "Waiting for " + st.waitsFor.map(x => "#" + x).join(", ")
    if (kind === "ready" && n && n.done === n.total) return n.total === 1 ? "Its task done" : "All " + n.total + " done"
    return kind === "land" && st.landWord ? st.landWord + "?" : label(kind)
}
// The label says the count of the tasks inside already: a row doesn't add it again
function saysCount(st) { return !!st.inner && (st.kind === "effort" || (st.kind === "ready" && st.inner.done === st.inner.total)) }

// The label with what its session still runs in the background between turns (#4009): it takes messages as ever,
// and Stop ends what runs
function labelWith(st, kind) {
    const n = (st.background || []).length
    const base = stateLabel(st, kind === undefined ? st.kind : kind)
    return n ? (base ? base + " · " : "") + (n === 1 ? "1 command" : n + " commands") + " in the background" : base
}

// The kinds Seen takes out of Needs you (needsYou, seeable, below)
const SEEABLE = ["replied", "done", "failed"]

// Needs you is what needs the user now (#3920): a question (asking, permission) always; a task a session said waits for
// them (task.waiting, track.py: a session in a terminal, which Tasks doesn't see otherwise); and a session that ended
// its turn (replied, done) or broke off (failed), until its reply is read (seen, or Seen). A task moved later (Later, or a due
// ahead) stays out until then, unless it asks; one that waits or is ready too (held, #4487), till its due comes. A
// failed turn leaves with Seen too (#4941), never by its page opening: a turn that broke off is worth a look first. A plan ready (#4121) stays until Accept plan, and an effort
// (accepted, or a run ended with open tasks inside, #4932) is out, as it waits for its tasks inside. A ready one (Claude said it's done, #4054) stays, read or not,
// until your Done, and one whose branch waits to land (#4066) until it has landed: only you mark a task done. A done task's session that still asks too (#3904: done before
// its run asked about another task's commit): its question waits all the same. now: cli.py's "YYYY-MM-DDTHH:MM"
function needsYou(task, st, now) {
    if (st.kind === "asking" || st.kind === "permission") return true
    if (task.done) return false
    if (held(task, st, now)) return false
    if (task.waiting || st.kind === "ready" || st.kind === "land" || st.kind === "plan" || st.kind === "uncommitted") return true
    if (later(task, now)) return false
    if (SEEABLE.indexOf(st.kind) >= 0) return !seen(task, st)
    return false
}

// What Seen takes out of Needs you without touching the task (#4941: a run that only checked upstream and left its
// task open on purpose sat there as Your turn, Done its only way out): a reply or a turn that broke off, until the
// next one. A plan, Ready, a branch to land, a question or a session's waiting stay: those want an answer. now as
// needsYou's; without it a due ahead isn't asked about
function seeable(task, st, now) {
    return !!task && !!st && !task.done && !task.waiting && SEEABLE.indexOf(st.kind) >= 0 && !seen(task, st) && !later(task, now)
}

// When it came to Needs you (ms), for the list's order (#4083: the oldest first, so a new question or Ready comes last):
// the earliest of the reasons it is there that hold now. A question when it was asked (a run's ask.at; a terminal's
// session as its status last changed), waiting when it began (waiting_at, track.py), Ready when Claude said so
// (ready_at), a branch waiting to land at its last commit (land_at), a reply unread or a failed turn as its turn ended.
// Only what holds counts: a reply read, or one of a task moved later, isn't a reason any more. Every one is kept on
// disk, so the order stays across a restart; 0 when none is known (a closed terminal's reply)
function entered(task, st, now) {
    const at = [], asked = []
    if (st.kind === "asking" || st.kind === "permission") asked.push(st.ask && st.ask.at || st.ended || st.since)
    if (!task.done) {
        if (task.waiting) at.push(stampMs(task.waiting_at))
        // A branch waiting to land is Ready too (Claude's done): it has been on the list since the earlier
        if (st.kind === "ready" || st.kind === "land") at.push(stampMs(task.ready_at))
        if (st.kind === "land") at.push(task.land_at)
        // Uncommitted: since Claude said it was ready, or as its ✅ turn ended
        if (st.kind === "uncommitted") at.push(stampMs(task.ready_at) || st.ended)
        if (st.kind === "plan") at.push(stampMs(task.plan_at))
        if (SEEABLE.indexOf(st.kind) >= 0 && !seen(task, st))
            if (!later(task, now)) at.push(st.ended)
    }
    // What waited out its due ahead (held, #4487) came as the due did: a reason older than its due arrived then
    const due = dueMs(task)
    const known = at.filter(t => t > 0).map(t => Math.max(t, due)).concat(asked.filter(t => t > 0))
    return known.length ? Math.min.apply(null, known) : 0
}

// The due in ms (local time; a day without a time from its start), 0 for none
function dueMs(task) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(task.due || "")
    return m ? new Date(+m[1], m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0)).getTime() : 0
}

// ics.stamp()'s "20261201T093000Z" (UTC) in ms; 0 for none
function stampMs(s) {
    const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z?$/.exec(s || "")
    return m ? Date.UTC(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : 0
}

// Needs you's rows, the oldest arrival first; an unknown arrival before them all (it is older than what is known),
// and the same moment by number
function byArrival(tasks, states, now) {
    const at = {}
    for (const t of tasks) at[t.id] = entered(t, states[t.id] || {}, now)
    return tasks.sort((a, b) => (at[a.id] - at[b.id]) || (a.number || 0) - (b.number || 0))
}

// Needs you's rows in the places they had while the view stays open (#4195): a row whose reason changes (its branch
// landed, so Land gave way to Done; a question answered with another to come) keeps its place, so the next button is
// where the last one was. order: the ids as last shown; rows new since then come after them, in their own order, and
// the ones gone just drop. A view left and opened again starts from the arrival order (byArrival)
function keepPlaces(rows, order) {
    if (!order || !order.length) return rows
    const at = {}
    order.forEach((id, i) => { at[id] = i })
    return rows.filter(t => t.id in at).sort((a, b) => at[a.id] - at[b.id]).concat(rows.filter(t => !(t.id in at)))
}

// Its due is ahead: a day after today's, or a time after now's. A task due today without a time isn't
function later(task, now) {
    if (!task.due || !now) return false
    return task.due.length <= 10 ? task.due > now.slice(0, 10) : task.due.slice(0, 16) > now.slice(0, 16)
}

// The user has read the session's reply (seen.py: the page opened after its turn). A turn that ended after the mark
// is a new one; when its end isn't known (a closed terminal's session), a last line other than the one read is
function seen(task, st) {
    const m = task.seen
    if (!m) return false
    if (st.ended) return st.ended <= (m.at || 0)
    return (m.last || "") === (st.last || "")
}

// The page shows a reply not yet read: the window marks it (cli.py seen) as it opens
function unread(task, st) {
    return !!task && !task.done && (st.kind === "replied" || st.kind === "done") && !seen(task, st)
}

// Its session runs now (#3899): a turn here or a terminal session, working or asking the user something (#3912),
// a done task's too (#3904). The asking ones are in Needs you too; the row's state (Asks you, in its colour) tells
// them from the working
function running(task, st) { return ["working", "asking", "permission"].indexOf(st.kind) >= 0 }

// How long it has worked, for Running's rows: "40 s", "12 min", "1 h 5 min"; "" when the start isn't known
// since and now in ms. Anything else (a cli.py "YYYY-MM-DDTHH:MM" now, an empty or unread start) gives "": the
// caller shows the state alone, never "NaN h" (#4988)
function duration(since, now) {
    if (typeof since !== "number" || typeof now !== "number" || !isFinite(since) || !isFinite(now) || !since || !now) return ""
    const s = Math.max(0, Math.floor((now - since) / 1000))
    if (s < 60) return s + " s"
    const m = Math.floor(s / 60)
    return m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "")
}

// The word before the line under a title: the session's state, or for a task waiting with no session here Waits for
// you, or where its question is when another task's session asks it (waiting_by, #3904)
function kindLabel(task, st) {
    if (st.kind && st.kind !== "closed") return stateLabel(st, st.kind)
    if (!task.waiting || task.done) return ""
    if (st.heldUntil) return "Needs you " + st.heldUntil
    return task.waiting_by ? "Asks in #" + task.waiting_by : "Waits for you"
}

// The done tasks with an open one inside them at any depth, {id: true} (#4403): #4364 was done with #4396 open inside,
// and #3185's page said 3/3 while its Done named #4396. Such a one counts as open in its parent's count, and its row
// on the page isn't struck through. Undone reopens the chain now (lib/inner_done.reopen_up), but files from before,
// a move into a done task or another computer's change can still leave one. Kept for the last tasks array given, as
// children() asks once per row
let unsettledFor = null, unsettledIds = {}
function unsettled(tasks) {
    if (tasks === unsettledFor) return unsettledIds
    const byId = {}, out = {}
    for (const t of tasks) byId[t.id] = t
    for (const t of tasks) if (!t.done) {
        // Up from each open one: its done ancestors; 20 levels at most, as lib/inner_done.py's DEPTH, a loop mustn't hang
        let up = byId[t.parent]
        for (let i = 0; up && i < 20; i++, up = byId[up.parent]) if (up.done) out[up.id] = true
    }
    unsettledFor = tasks
    unsettledIds = out
    return out
}
// Done, and nothing open inside it at any depth: what the counts and the page count as done
function settled(t, tasks) { return !!t.done && !unsettled(tasks)[t.id] }

// The tasks directly inside each task, {done, total} by its id, in one pass over them all (state() reads it per task)
function innerCounts(tasks) {
    const out = {}
    for (const t of tasks) if (t.parent) {
        const n = out[t.parent] || (out[t.parent] = { done: 0, total: 0 })
        n.total++
        if (settled(t, tasks)) n.done++
    }
    return out
}

// The tasks directly inside task: the open ones first, in their order, then the done. A done one with an open task
// inside (unsettled) comes first among the done, its row a copy with unsettled: true and its own count, inner (#4403)
function children(task, tasks) {
    const loose = unsettled(tasks)
    const inner = tasks.filter(t => t.parent && t.parent === task.id)
                       .map(t => loose[t.id] ? Object.assign({}, t, { unsettled: true, inner: children(t, tasks) }) : t)
                       .sort((a, b) => (a.done - b.done) || (!!b.unsettled - !!a.unsettled)
                                       || cmp(a.order, b.order) || (a.number || 0) - (b.number || 0))
    return { total: inner.length, done: inner.filter(t => t.done && !t.unsettled).length, tasks: inner }
}

// "2 files uncommitted in ~/Projects/x" (#4303): Uncommitted's line, and Done's question
function uncommittedWords(u) {
    if (!u) return ""
    return (u.count === 1 ? "1 file" : u.count + " files") + " uncommitted in " + u.folder
}

// What the user's Done would leave behind (#4303): its run's files uncommitted, its commits not landed, or why it
// waits; [] for nothing. The window and Companion ask first, then give `done --anyway`
function waitsStill(task) {
    if (!task || task.done) return []
    // Its branch's commits not landed (#4700): "2 commits not in dev", one per repo (lib/landing.py held_words)
    const unlanded = (task.lands || []).map(l => l.held).filter(w => w)
    return (task.uncommitted ? [uncommittedWords(task.uncommitted)] : []).concat(unlanded, task.waiting ? [task.waiting] : [])
}

// The steps the user does themselves not ticked yet (lib/steps.py, #4205): the row's mark, Done's question
function openSteps(task) {
    return (task && !task.done && task.steps || []).filter(s => !s.done)
}

// Its open tasks inside, at any depth (#4084): the user's Done asks first, as it marks them done too (lib/inner_done.py)
function openInside(task, tasks) {
    const out = [], seen = {}
    let level = [task.id]
    seen[task.id] = true
    while (level.length) {
        const next = []
        for (const t of tasks) if (t.parent && level.indexOf(t.parent) >= 0 && !seen[t.id]) {
            seen[t.id] = true
            next.push(t.id)
            if (!t.done) out.push(t)
        }
        level = next
    }
    // In the page's order (children's), for the question that names the first of them
    return out.sort((a, b) => cmp(a.order, b.order) || (a.number || 0) - (b.number || 0))
}

// Ctrl+D on the marked tasks (#4084, TaskEdits.toggleDoneAll): the open ones not inside another marked one (tops) are
// done, each with its open tasks inside; extra are those inside not marked themselves, which the user is asked about.
// withInner whenever any are inside, marked or not (#4767): cli.py refuses a done with open tasks inside without it
function doneMarked(open, tasks) {
    const marked = {}, covered = {}, extra = []
    for (const t of open) marked[t.id] = true
    for (const t of open) for (const i of openInside(t, tasks)) {
        if (covered[i.id]) continue
        covered[i.id] = true
        if (!marked[i.id]) extra.push(i)
    }
    return { tops: open.filter(t => !covered[t.id]), extra: extra, withInner: Object.keys(covered).length > 0 }
}

// The sidebar: Needs you, Running, Today, Upcoming, the projects (lists), Done
// With more projects than this and one pinned at least, those not pinned fold under More (#3908)
const FOLD_OVER = 5
// fold.keep for Archived's row (#5910): no project's id, as no list's folder starts with a dot
const KEEP_ARCHIVED = ".archived"

// Projects in the user's order (lib/pin.py): the pinned by their number, then the rest, those with a place of their own
// first (#4817) and the others as they came, by name. A number two have is the name's to decide, so the index's: sort
// needn't keep equal ones as they were
function ordered(lists) {
    const key = l => l.pinned > 0 ? [0, l.pinned] : l.place > 0 ? [1, l.place] : [2, 0]
    return lists.map((l, i) => ({ l: l, k: key(l).concat(i) }))
                .sort((a, b) => a.k[0] - b.k[0] || a.k[1] - b.k[1] || a.k[2] - b.k[2]).map(x => x.l)
}

function projectRow(l) {
    return { kind: "list", id: l.id, name: l.name, glyph: l.icon || "folder", tint: l.color || "", count: l.open,
             pinned: l.pinned || 0, archived: !!l.archived }
}

// Archived's page (#5910): the archived projects as the sidebar's rows, each with the day it was archived (at, "" when
// its file doesn't say), the latest first, those of a day by name
function archivedRows(lists, tasks) {
    return counted(lists.filter(l => l.archived), tasks)
        .map(l => Object.assign(projectRow(l), { at: l.archived_at || "" }))
        .sort((a, b) => cmp(b.at, a.at) || cmp(a.name.toLowerCase(), b.name.toLowerCase()))
}

// The sidebar's projects (#3908): none pinned, or a few projects, all of them in their order (ordered: the pinned
// first); else the pinned, then More, under which the rest when it is open. fold: { open, keep }: keep is
// a project not pinned that shows under a closed More all the same, the one on show (⌘K went to it, or More closed
// over it)
// An archived project (#3945) is left out, but for the kept one (⌘K or Archived's page went to it), last
function projectRows(lists, fold) {
    const row = projectRow
    const kept = fold && fold.keep ? lists.filter(l => l.archived && l.id === fold.keep).map(row) : []
    lists = ordered(lists.filter(l => !l.archived))
    const pinned = lists.filter(l => l.pinned > 0)
    const rest = lists.filter(l => !(l.pinned > 0))
    if (!pinned.length || lists.length <= FOLD_OVER) return pinned.concat(rest).map(row).concat(kept)
    const open = !!(fold && fold.open)
    const out = pinned.map(row)
    out.push({ kind: "more", name: "More", glyph: open ? "chevron-down" : "chevron-right", count: "", open: open })
    for (const l of rest) if (open || (fold && l.id === fold.keep)) out.push(row(l))
    return out.concat(kept)
}

// A project's row (from) dropped before the row `to`, or after it, among the sidebar's rows (#4817): { off, other,
// after }, ProjectPins.moveTo's: not pinned or pinned, and the project it goes beside ("" under a closed More, which shows
// none). null where it was already. The group is that of the rows it lands between: over More's heading it is
// pinned, under it not. With few projects there is no heading, and between the two groups it stays in its own
function dropPlace(rows, from, to, after) {
    const d = rows[from], at = after ? to + 1 : to
    const spot = r => r && (r.kind === "more" || r.kind === "list" && !r.archived) ? r : null
    const above = spot(rows[at - 1]), below = spot(rows[at])
    if (!d || !above && !below || above === d || below === d) return null
    const by = (r, after) => ({ off: !(r.pinned > 0), other: r.id, after: after })
    if (above && above.kind === "more") return below ? by(below, false) : { off: true, other: "", after: false }
    if (!below || below.kind === "more") return above ? by(above, true) : null
    return above && above.pinned > 0 && !(below.pinned > 0) && d.pinned > 0 ? by(above, true) : by(below, false)
}

// The open tasks Today and Upcoming show: not an archived project's (#3945). Needs you, Running, search and Done show
// those all the same, as a run there may still ask
function current(tasks, lists) {
    const gone = {}
    for (const l of lists || []) if (l.archived) gone[l.id] = true
    return tasks.filter(t => !t.done && !gone[t.list_id])
}

// A project's own rows, for its page and its count alike: the open tasks not inside another open one. Only an open parent
// takes a task into its page: one inside a done task is a row of the project's own (#4767)
function ownTasks(tasks) {
    const open = tasks.filter(t => !t.done), ids = {}
    for (const t of open) ids[t.id] = true
    return open.filter(t => !(t.parent && ids[t.parent]))
}

// The projects with the count their page's heading has (#5850), in the place of list --json's open, which has the tasks
// inside others too: the sidebar said 76 beside a page of 60
function counted(lists, tasks) {
    const n = {}
    for (const t of ownTasks(tasks)) n[t.list_id] = (n[t.list_id] || 0) + 1
    return lists.map(l => Object.assign({}, l, { open: n[l.id] || 0 }))
}

function sources(tasks, lists, states, today, now, fold, quickCount) {
    const open = current(tasks, lists)
    // Needs you and Running count done tasks too: their sessions may still work or ask (#3904)
    const rows = [
        { kind: "needs", name: "Needs you", glyph: "bell-dot", count: tasks.filter(t => needsYou(t, states[t.id] || {}, now)).length },
        { kind: "running", name: "Running", glyph: "activity", count: tasks.filter(t => running(t, states[t.id] || {})).length },
        { kind: "today", name: "Today", glyph: "sun", count: ownRows(open.filter(t => t.due && t.due.slice(0, 10) <= today)) },
        { kind: "upcoming", name: "Upcoming", glyph: "calendar", count: ownRows(open.filter(t => t.due)) }
    ]
    // Quick tasks (#4489) under Needs you: a notification's Later and the steps of the user's own, from QuickData. Only
    // where the window gives their count: Companion's view has none yet (#4493)
    if (quickCount !== undefined) rows.splice(1, 0, { kind: "quick", name: "Quick tasks", glyph: "zap", count: quickCount })
    for (const r of projectRows(counted(lists, tasks), fold)) rows.push(r)
    // The archived projects' page (#5910), after the projects: only when there are any. With a More it is the last under
    // it, so out of sight while that is closed, but for when it is on show (keep)
    const archived = lists.filter(l => l.archived).length, more = rows.find(r => r.kind === "more")
    if (archived && (!more || more.open || !!fold && fold.keep === KEEP_ARCHIVED)) rows.push({ kind: "archived", name: "Archived", glyph: "archive", count: archived })
    rows.push({ kind: "done", name: "Done", glyph: "circle-check", count: "" })
    return rows
}

// Upcoming's days by name, Today included (as the old window's); what comes after is under Later
const UPCOMING_DAYS = 7
// The headings' weekdays in English, as the rest of the UI: not the locale's (Companion's page showed Finnish "ke")
// nor the abbreviation with a date the desktop had ("Wed 16.12."): within a week the name alone says the day (#4989)
const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

// A view's tasks. A project shows its top level (tasks inside another are in that one's page), the others every
// task that belongs, inner ones too. Upcoming's rows are copies with their heading in `section` (Overdue, a day by
// dayHeading, Later), which the list's sections need side by side
function shown(view, tasks, states, today, now, lists) {
    if (!view || view.kind === "quick" || view.kind === "archived") return []     // QuickList's and ArchivedList's rows, not tasks
    if (view.kind === "done")
        return tasks.filter(t => t.done).sort((a, b) => (b.completed || "").localeCompare(a.completed || "")).slice(0, 100)
    if (view.kind === "needs") return byArrival(tasks.filter(t => needsYou(t, states[t.id] || {}, now)), states, now)
    // Every project's, the longest at work first (its start; an unknown one last), so the rows keep their places
    if (view.kind === "running") return tasks.filter(t => running(t, states[t.id] || {}))
            .sort((a, b) => ((states[a.id].since || Infinity) - (states[b.id].since || Infinity)) || (a.number || 0) - (b.number || 0))
    if (view.kind === "today") return current(tasks, lists).filter(t => t.due && t.due.slice(0, 10) <= today).sort(byDue)
    if (view.kind === "upcoming") return byDay(current(tasks, lists).filter(t => t.due), today)
    if (view.kind === "search") return found(tasks, view.query)
    // A project under the same headings as Upcoming (Jari, #3881), and those without a due last, in the user's order
    const mine = ownTasks(tasks).filter(t => t.list_id === view.id)
    return byDay(mine.filter(t => t.due), today)
        .concat(mine.filter(t => !t.due).sort(byDue).map(t => Object.assign({}, t, { section: "No due" })))
}

// Whether every one of these tasks is no more (trashed, here or elsewhere): a menu open on them closes (#6122)
function gone(ts, tasks) {
    return ts.length > 0 && !ts.some(t => tasks.some(x => x.id === t.id))
}

// How many rows of their own Today's or Upcoming's tasks make (nest): the sidebar's count as the heading's (#4120)
function ownRows(rows) {
    const here = {}
    for (const r of rows) here[r.id] = true
    return rows.filter(r => !(r.parent && here[r.parent] && r.parent !== r.id)).length
}

// Every list view, a project's, Today, Upcoming and the search (#4120, #4175): a row with open tasks inside has their
// count as a chip (InnerChip), and while it is open (open: {id: true}, InnerFold.qml) all its open inner tasks are
// rows under it, indented, the view's or not; done ones are only in the count. A row with one of its tasks above it in
// the view (its parent, or that one's parent) isn't a row of its own but goes under that one, so it isn't shown twice.
// One whose tasks aren't in the view stays a row of its own and names the task it is in (`inside`). Every row gets
// its `depth` and `nested`, the number of open tasks under it; an inner row takes its parent's heading (`section`), so
// Upcoming's days stay in one piece, and keeps its own in `ownSection` for its due (dueText). Other views are as they were
// In the search nothing found stays out of sight (#6185): one goes under its task only where the tasks between are open,
// else it is a row of its own with its `inside`. Nothing is opened for it, so the folds are as they were after the search
const NESTED_VIEWS = { list: true, today: true, upcoming: true, search: true }
function nest(rows, view, tasks, open) {
    if (!view || !NESTED_VIEWS[view.kind]) return rows
    const here = {}, byId = {}, kids = {}
    for (const r of rows) here[r.id] = r
    for (const t of tasks) byId[t.id] = t
    for (const t of tasks) if (t.parent && t.parent !== t.id && !t.done) (kids[t.parent] = kids[t.parent] || []).push(t)
    for (const id in kids) kids[id].sort((a, b) => cmp(a.order, b.order) || (a.number || 0) - (b.number || 0))
    const finds = view.kind === "search"
    // Under a task of the view, through open ones only: a done one between them isn't opened, and would hide it
    function under(r) {
        if (r.done || r.exact) return false
        let p = r.parent
        for (let n = 0; p && p !== r.id && n < 50; n++) {
            const up = byId[p]
            if (!up || up.done || (finds && !(open && open[p]))) return false
            if (here[p]) return true
            p = up.parent
        }
        return false
    }
    const out = [], seen = {}
    function put(r, depth, section) {
        if (seen[r.id]) return
        seen[r.id] = true
        const inner = kids[r.id] || []
        const row = Object.assign({}, here[r.id] || r, { depth: depth, nested: inner.length })
        if (depth && section !== undefined && section !== row.section) { row.ownSection = row.section || ""; row.section = section }
        const up = !depth && r.parent ? byId[r.parent] : null
        if (up) row.inside = { number: up.number || 0, title: up.title || "" }
        out.push(row)
        if (open && open[r.id]) for (const k of inner) put(k, depth + 1, row.section)
    }
    for (const r of rows) if (!under(r)) put(r, 0, r.section)
    return out
}

// Upcoming's headings, for a project's tasks too: Overdue, the next days by name, then Later (section)
function byDay(dated, today) {
    return lateFirst(dated.sort(byDue)).map(t => Object.assign({}, t, {
        section: t.overdue ? "Overdue" : days(today, t.due.slice(0, 10)) < UPCOMING_DAYS ? dayHeading(today, t.due.slice(0, 10)) : "Later"
    }))
}

// A day's heading within the week ahead: Today, Tomorrow, then the weekday's whole name (Saturday)
function dayHeading(today, day) {
    const n = days(today, day)
    return n <= 0 ? "Today" : n === 1 ? "Tomorrow" : WEEKDAYS[new Date(day + "T12:00").getDay()]
}

// A project's tasks, and Today's: the soonest due first (an overdue one before them all). Jari 29.11.: a due says what
// comes next better than an order kept by hand. Those due at the same time (the same day without a time, or the same
// day and time) are in the user's own order (#3941), and those without a due come after them in it (order.py: ⌥↑ ⌥↓
// and a drag, Reorder.qml), as the old window's list. Among them priority first (#4871): high, normal, low, or the tier a
// move put a task in (rank, lib/order.py), so one dragged by hand stays where it was dropped
function rank(t) { return t.rank === undefined ? 1 : t.rank }
function byDue(a, b) {
    if (!!a.due !== !!b.due) return a.due ? -1 : 1
    return (a.due && b.due ? a.due.localeCompare(b.due) : 0) || rank(a) - rank(b) || cmp(a.order, b.order)
        || (a.number || 0) - (b.number || 0)
}

// The search (/, ⌘F, `tasks search`): every word in the title or the note, as `tasks list --query` (cli.py) and
// Claude's search find them, or a number (#42 or 42). Every project's, done ones too, under their project's name
// (`section`), the open first and Done last. A number alone is that task (`exact`, #6185): it comes first, a done one
// too, and its project's others after it, before those that only mention the number
function words(query) { return (query || "").toLowerCase().split(/\s+/).filter(w => w) }
function matches(t, ws) {
    const text = (t.title + "\n" + (t.note || "")).toLowerCase()
    return ws.every(w => text.indexOf(w) >= 0 || (/^#?\d+$/.test(w) && t.number === parseInt(w.replace("#", ""))))
}
function found(tasks, query) {
    const ws = words(query)
    if (!ws.length) return []
    const number = ws.length === 1 && /^#?\d+$/.test(ws[0]) ? parseInt(ws[0].replace("#", "")) : 0
    const asked = number ? tasks.find(t => t.number === number) : null
    const hit = tasks.filter(t => t !== asked && matches(t, ws)).map(t => Object.assign({}, t, { section: t.done ? "Done" : t.list }))
    // Its project's heading comes first with it, so that no project has two
    const first = asked ? [Object.assign({}, asked, { section: asked.list, exact: true })] : []
    const far = t => asked && t.list === asked.list ? 0 : 1
    const open = hit.filter(t => !t.done).sort((a, b) => far(a) - far(b) || a.list.localeCompare(b.list) || byDue(a, b))
    return first.concat(open, hit.filter(t => t.done).sort((a, b) => (b.completed || "").localeCompare(a.completed || "")))
}

// Late ones together at the top: a timed one from this morning sorts after today's all-day ones otherwise
function lateFirst(rows) { return rows.filter(t => t.overdue).concat(rows.filter(t => !t.overdue)) }

function days(today, day) { return Math.round((new Date(day + "T12:00") - new Date(today + "T12:00")) / 86400000) }

// The list's own order (order.py's key: a number or a string), as Python sorts it
function cmp(a, b) { return a === b ? 0 : a === undefined || a === null ? 1 : b === undefined || b === null ? -1 : a < b ? -1 : 1 }

// The line under a title: why it waits, Claude's last line when there is a session, else the note's first line of words.
// A run's closing line (the user's CLAUDE.md asks for "✅ Valmis: #N" last; a run may write "✅ #N valmis: what's left")
// says, in its mark, word and number, only what the row's state does (#4295): those go, and what is left of it shows,
// else the line before it in that reply (list --json's last_before), else the note's. Only a line that begins with ✅
// or Valmis is touched: "#12 is blocked" stays whole
function said(line) {
    const text = (line || "").trim()
    if (!/^(✅|valmis\b)/iu.test(text)) return text
    const rest = text.replace(/^✅?(?:[\s:.,;\u2013\u2014-]*(?:valmis\b|#\d+))*[\s:.,;\u2013\u2014-]*/iu, "")
    return rest.charAt(0).toUpperCase() + rest.slice(1)
}
function subline(task, st) {
    if (task.waiting && !task.done) return task.waiting
    if (st.kind === "uncommitted") return uncommittedWords(st.uncommitted)
    const last = said(st.last)
    if (last) return last
    // The line before is the same reply's only while st.last is task.last (a terminal's live line may be newer)
    if (st.last && st.last === task.last && task.last_before) return task.last_before
    const first = (task.note || "").split("\n").map(l => l.replace(/^[#>*\-\s]+|\[[ x]\]\s*/g, "").trim()).find(l => l)
    return first || ""
}

// The due as a row shows it in a view (#3923): what the view already says isn't said again. In Today, and under a
// day's heading (Upcoming, a project), the day goes and only its time stays ("19:00"), or nothing for an all-day
// one; a late one keeps its day, as does one under Later (its day is the news there)
function dueText(task, kind) {
    const label = task.due_label || ""
    if (!label || task.overdue) return label
    // An inner task under its own task's heading of another day (nest, #4120): its whole due
    if (task.ownSection !== undefined) return label
    const section = task.section || ""
    const dayShown = kind === "today"
        || ((kind === "upcoming" || kind === "list") && section !== "" && section !== "Later" && section !== "Overdue" && section !== "No due")
    if (!dayShown) return label
    return /T\d/.test(task.due || "") ? label.split(" ").pop() : ""
}
