.pragma library
// The Tasks runs the bottom bar leaves out from the moment their task is marked done (#5871). The done command takes
// ~0.6 s and the bar's next look at the sessions comes up to 4 s after it, and meanwhile the chip stood there inactive
// while the focus had moved on. So Tasks' window says at the press which tasks it marks done (hide), and once the
// command has answered, done or failed, that it has (settle): the bar then looks at the sessions afresh, and that look
// says what shows (looked). A failed Done's session is back with it. Pure, for the test (sessions_hidden_test.py).

// hidden: { task number: true once settled, false while the command runs }. numbers: "5871,5872", as the IPC gives it
function parse(numbers) { return String(numbers).split(",").filter(function (n) { return /^[1-9]\d*$/.test(n) }) }

function hide(hidden, numbers) {
    var out = Object.assign({}, hidden)
    parse(numbers).forEach(function (n) { out[n] = false })
    return out
}

function settle(hidden, numbers) {
    var out = Object.assign({}, hidden)
    parse(numbers).forEach(function (n) { if (n in out) out[n] = true })
    return out
}

// A look begun after the settled ones' commands is in: it knows them, so they are hidden by it or not at all
function looked(hidden) {
    var out = {}
    for (var n in hidden) if (!hidden[n]) out[n] = false
    return out
}

// Its time is up: one whose command never answered shows again, but a settled one waits for a look that knows it, however
// long Tasks doesn't answer the looks (#5966)
function expire(hidden) {
    var out = {}
    for (var n in hidden) if (hidden[n]) out[n] = true
    return out
}

// Only a run at rest: one at work or asking goes on after Done too, and the look after it would bring it back
function hides(hidden, row) { return !row.address && !!row.task && String(row.task) in hidden && row.status === "idle" }
