.pragma library

// What TasksNew shows of a task's Claude session, and which tasks a view has. Pure functions over cli.py's rows
// (list --json: number, parent, session, last), its runs (runs --json: the turns run inside Tasks, runs.py) and
// claude-sessions' (id, status, waitingFor, last, address: a terminal that shows the session).

// The session's state: "" (none), working (a turn runs, here or in a terminal), asking, permission, replied (it ended
// its turn: your move), done (its last line is the ✅ the task's prompt asks for), failed (the turn broke off),
// stopped (Stop ended it), closed (nothing runs: the conversation stays, Continue goes on with it)
function state(task, sessions, runs) {
    if (!task.session) return { kind: "", address: "", last: "", running: false }
    const live = sessions.find(s => s.id === task.session)
    const run = (runs || {})[task.session]
    const last0 = task.last || ""
    // A turn running here: working, or waiting for Allow or Deny (run.ask: permit.py's question)
    if (run && run.running)
        return { kind: run.ask ? "permission" : "working", address: live ? live.address : "", last: last0,
                 running: true, queued: run.queued, ask: run.ask || null }
    if (!live) {
        const kind = /^✅/.test(last0) ? "done" : !run ? "closed" : run.status === "error" ? "failed"
                   : run.status === "cancelled" ? "stopped" : run.status === "done" ? "replied" : "closed"
        return { kind: kind, address: "", last: kind === "failed" && run.message ? run.message : last0, running: false }
    }
    const last = live.last || task.last || ""
    let kind = "replied"
    if (live.status === "busy") kind = "working"
    else if (live.status === "waiting") kind = live.waitingFor && live.waitingFor !== "input needed" ? "permission" : "asking"
    else if (/^✅/.test(last)) kind = "done"
    return { kind: kind, address: live.address, last: last, running: false }
}

const LABELS = { working: "Working", asking: "Asks you", permission: "Wants permission", replied: "Your turn",
                 done: "Finished", failed: "Didn't finish", stopped: "Stopped", closed: "Session closed", "": "" }
function label(kind) { return LABELS[kind] || "" }

// Claude waits for the user: an open task whose session asks or has ended its turn
function needsYou(task, st) {
    return !task.done && ["asking", "permission", "replied", "done", "failed"].indexOf(st.kind) >= 0
}

function children(task, tasks) {
    // The open ones first, in their order, then the done
    const inner = tasks.filter(t => t.parent && t.parent === task.id)
                       .sort((a, b) => (a.done - b.done) || cmp(a.order, b.order) || (a.number || 0) - (b.number || 0))
    return { total: inner.length, done: inner.filter(t => t.done).length, tasks: inner }
}

// The sidebar: Needs you, Today, the projects (lists), Done
function sources(tasks, lists, states, today) {
    const open = tasks.filter(t => !t.done)
    const rows = [
        { kind: "needs", name: "Needs you", glyph: "bell-dot", count: open.filter(t => needsYou(t, states[t.id] || {})).length },
        { kind: "today", name: "Today", glyph: "sun", count: open.filter(t => t.due && t.due.slice(0, 10) <= today).length }
    ]
    for (const l of lists) rows.push({ kind: "list", id: l.id, name: l.name, glyph: "folder", count: l.open })
    rows.push({ kind: "done", name: "Done", glyph: "circle-check", count: "" })
    return rows
}

// A view's tasks. A project shows its top level (tasks inside another are in that one's page), the others every
// task that belongs, inner ones too
function shown(view, tasks, states, today) {
    if (!view) return []
    if (view.kind === "done")
        return tasks.filter(t => t.done).sort((a, b) => (b.completed || "").localeCompare(a.completed || "")).slice(0, 100)
    const open = tasks.filter(t => !t.done)
    if (view.kind === "needs") return open.filter(t => needsYou(t, states[t.id] || {}))
    if (view.kind === "today") return open.filter(t => t.due && t.due.slice(0, 10) <= today)
            .sort((a, b) => a.due.localeCompare(b.due))
    const ids = {}
    for (const t of tasks) ids[t.id] = true
    return open.filter(t => t.list_id === view.id && !(t.parent && ids[t.parent])).sort(byDue)
}

// A project's tasks: the soonest due first (an overdue one before them all), those without a due after, each group by
// number. Jari 29.11.: a due says what comes next better than an order kept by hand
function byDue(a, b) {
    if (!!a.due !== !!b.due) return a.due ? -1 : 1
    return (a.due && b.due ? a.due.localeCompare(b.due) : 0) || (a.number || 0) - (b.number || 0)
}

// The list's own order (order.py's key: a number or a string), as Python sorts it
function cmp(a, b) { return a === b ? 0 : a === undefined || a === null ? 1 : b === undefined || b === null ? -1 : a < b ? -1 : 1 }

// The line under a title: Claude's last line when there is a session, else the note's first line of words
function subline(task, st) {
    if (st.last) return st.last
    const first = (task.note || "").split("\n").map(l => l.replace(/^[#>*\-\s]+|\[[ x]\]\s*/g, "").trim()).find(l => l)
    return first || ""
}
