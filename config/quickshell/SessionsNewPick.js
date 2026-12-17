.pragma library
// The new-session panel's keyboard pick (SessionsNewPanel.qml), kept by what it is: a task's number, "new" for New
// session, null for none. Not by index: the panel's 5 s poll replaces its tasks, and a task above the highlighted one
// done or added elsewhere would shift an index, so Enter started another task than the one highlighted (#4761).
// Pure, for sessions_new_pick_test.py.

// The pick's row now: a task's index, tasks.length for New session, -1 for none or a task that's gone
function index(pick, tasks) {
    if (pick === null || pick === undefined) return -1
    if (pick === "new") return tasks.length
    for (var i = 0; i < tasks.length; i++) if (tasks[i].number === pick) return i
    return -1
}

// The pick for row i
function at(i, tasks) {
    return i >= 0 && i < tasks.length ? tasks[i].number : i === tasks.length ? "new" : null
}

// ↓ (step 1) or ↑ (-1) from the pick, wrapping over the tasks and New session
function move(pick, tasks, step) {
    var n = tasks.length + 1, i = index(pick, tasks)
    return at(step > 0 ? (i + 1) % n : i <= 0 ? n - 1 : i - 1, tasks)
}
