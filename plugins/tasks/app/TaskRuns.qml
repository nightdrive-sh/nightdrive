import QtQuick
import Quickshell
import qs.kit
import "Status.js" as Status

// A task's runs, started from the window (shell.qml: work): Create plan and Do task (or Stop, or the terminal that
// shows the session), the session in a terminal of its own, Try, what the task's worktree has to try (#3913), and
// Land, once its branch waits to land (#4066).
// Split from shell.qml (#3932); the conversation itself (send, permit) stays there.
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: openTask, states, sessions, open, load, started, pollRuns, askFolder
    required property var cli
    required property var toast
    required property var page          // TaskPage: Try's menu opens under its button
    property bool starting: false
    property string startKind: ""      // "plan" or "do" while starting: the pressed button turns its glyph (#4004)
    property string startId: ""        // and the task's, as ⇧⏎ in the list starts one that isn't the open page's
    property var trial: []
    // The Claude account a new session of the open task starts on (#3895): its project's default, or one picked
    // beside Create plan. Only with several accounts, and only before the task has a session: one begun stays on its own.
    property var accounts: []
    property string account: ""
    readonly property bool picksAccount: accounts.length > 1 && !!app.openTask && !app.openTask.session

    // ⏎ on a task's page: the strong button, but nothing while Claude's card waits (Allow / Deny, a question; #4056).
    // The button is Stop then, and an Enter meant for the card or the field stopped the turn, with the tool calls
    // it waited to make. A click on Stop still stops it.
    function enterKey() {
        const t = app.openTask
        if (t && (app.states[t.id] || {}).ask) {
            toast.show("Claude waits for your answer on its card: ⏎ does nothing until then")
            return
        }
        start("do")
    }
    // Create plan and Do task: a turn of the task's session inside Tasks (work.start, runs.py), no terminal. While
    // a turn runs the same button stops it; a terminal that shows the session is brought forward. A project
    // without a folder asks for one first. A task given (⇧⏎ in the list) starts without opening its page; one just
    // added (New task's ⇧⏎, #3922) whose project has no folder opens, the question over it saying why it waits.
    // key: an Ask menu row in mode plan or do (#3980), whose prompt goes after the task's (`start --question`)
    function start(kind, task, added, key) {
        const t = task || app.openTask
        if (!t) return
        const st = app.states[t.id] || {}
        if (st.pending) { toast.show("#" + t.number + " is starting"); return }     // its start's answer comes first (#4356)
        if (kind === "do" && st.running) {
            cli.run(["stop", "--json", t.id], (d, err) => d ? app.pollRuns() : toast.show(err, { danger: true }))
            return
        }
        if (kind === "do" && st.address) {
            Quickshell.execDetached(["hyprctl", "dispatch", `hl.dsp.focus({window="address:${st.address}"})`])
            return
        }
        // A session outside Tasks working on it (a terminal's, #3994): the first press says so instead of starting a
        // second one beside it; the same again within a few seconds starts it all the same
        const out = !t.session ? Status.outside(t, app.sessions) : null
        if (out && out.kind !== "ended" && armed !== t.id + ":" + kind) {
            armed = t.id + ":" + kind
            disarm.restart()
            toast.show("#" + t.number + " is worked on in a terminal (" + (out.name || "a Claude session") + ", "
                       + out.label.toLowerCase() + "): " + (kind === "plan" ? "Create plan" : "Do task")
                       + " again starts a second session beside it.")
            return
        }
        armed = ""
        starting = true
        startKind = kind
        startId = t.id
        hold(t.id, kind)
        const acct = picksAccount && app.openTask.id === t.id && account ? ["--account", account] : []
        const row = key ? ["--question", key] : kind === "plan" ? ["--plan"] : []
        cli.run(["start", "--json"].concat(row, acct, [t.id]), (d, err) => {
            starting = false
            startKind = ""
            if (d) settle(t.id, d.session)
            else drop(t.id)
            if (d) { toast.show((kind === "plan" ? "Planning #" : d.resumed ? "Going on with #" : "Working on #") + d.number); app.started(); return }
            if (/no folder/.test(err) && added) {
                app.open(t)
                app.askFolder(t.list_id, t.list, () => start(kind, t, false, key), "#" + t.number + " is added. Claude can start on it once "
                              + t.list + " has a folder on this computer to work in, e.g. ~/dotfiles. Each computer has its own; it isn't synced.")
            }
            else if (/no folder/.test(err)) app.askFolder(t.list_id, t.list, () => start(kind, t, false, key))
            // Started meanwhile elsewhere (tasks_run, a notification's Do task; #4336): its run, not a second one
            else if (/is already running/.test(err)) {
                app.pollRuns()
                if (!app.openTask || app.openTask.id !== t.id) app.open(t)
                toast.show("#" + t.number + " is already running: its turn goes on.")
            }
            else toast.show(err, { danger: true })
        })
    }
    // ⇧⏎ on the list's marked tasks (#5089): Do task for each, a session of its own, one start after another (cli's
    // queue) and one toast for them all. The marks of those that start go at once, so a key pressed meanwhile doesn't
    // act on them. One that needs a look of its own (at work, in a terminal) keeps its mark, and the toast says why
    function startAll(ts) {
        if (ts.length === 1) {          // as without marks, its questions too; its mark stays until it starts
            const t = ts[0]
            if ((app.states[t.id] || {}).running) toast.show("#" + t.number + " is already working")
            else start("do", t)
            if (pending[t.id]) app.marks.drop([t])
            return
        }
        const go = [], left = []
        for (const t of ts) {
            const st = app.states[t.id] || {}, out = !t.session ? Status.outside(t, app.sessions) : null
            if (st.pending) left.push("#" + t.number + " is starting")
            else if (st.running) left.push("#" + t.number + " is already working")
            else if (st.address || (out && out.kind !== "ended")) left.push("#" + t.number + " is open in a terminal")
            else go.push(t)
        }
        if (!go.length) { toast.show(left.join("; ")); return }
        app.marks.drop(go)
        for (const t of go) hold(t.id, "do")
        const begun = [], homeless = []
        let waiting = go.length, failed = false
        const ended = () => {
            const said = begun.length ? ["Working on " + (begun.length === 1 ? "#" + begun[0] : begun.length + " tasks")] : []
            if (said.length || left.length) toast.show(said.concat(left).join("; "), failed ? { danger: true } : undefined)
            app.started()
            // One folder is asked for at a time: the first project's, then its tasks start; another's are named
            if (!homeless.length) return
            const first = homeless[0]
            app.askFolder(first.list_id, first.list, () => startAll(homeless.filter(t => t.list_id === first.list_id)))
        }
        for (const t of go) cli.run(["start", "--json", t.id], (d, err) => {
            if (d) { settle(t.id, d.session); begun.push(d.number) }
            else {
                drop(t.id)
                if (/no folder/.test(err)) { homeless.push(t); left.push("#" + t.number + " waits for " + t.list + "'s folder") }
                else if (/is already running/.test(err)) left.push("#" + t.number + " is already working")
                else { failed = true; left.push("#" + t.number + ": " + err) }
            }
            if (--waiting === 0) ended()
        })
    }
    // The row shows the turn at once (#4356): a start takes a moment (cli.py start, its worktree), and the row stayed
    // as it was until the runs' next read. pending, by task id ({kind, at, session}), makes its state working
    // (Status.pending) until the runs say so themselves, the start fails (dropped: the row as it was, the toast why),
    // or, a turn that ended before a read saw it, a while has passed.
    property var pending: ({})
    function hold(id, kind) { const p = Object.assign({}, pending); p[id] = { kind: kind, at: Date.now(), session: "", settled: 0 }; pending = p }
    function drop(id) { if (!pending[id]) return; const p = Object.assign({}, pending); delete p[id]; pending = p }
    function settle(id, session) {
        if (!pending[id]) return
        const p = Object.assign({}, pending); p[id] = Object.assign({}, p[id], { session: session || "", settled: Date.now() }); pending = p
        app.pollRuns()
        settleTimer.restart()
    }
    // A read of the runs: a held task whose session's turn shows there (running, or ended after the start) has its own state
    function runsRead(runs) {
        for (const id in pending) {
            const h = pending[id], r = h.session && runs[h.session]
            if (r && (r.running || (r.at || 0) >= h.at - 1000)) drop(id)
        }
    }
    Timer {
        id: settleTimer; interval: 1000; repeat: true
        running: Object.keys(root.pending).length > 0
        // Only those already started time out; one still starting waits for its answer
        onTriggered: { for (const id in root.pending) { const h = root.pending[id]; if (h.settled && Date.now() - h.settled > 15000) root.drop(id) } }
    }
    property string armed: ""           // "id:kind" pressed once while a terminal's session works on it
    Timer { id: disarm; interval: 6000; onTriggered: root.armed = "" }
    // The terminal of the session outside Tasks that works on it (#3994), brought forward
    function showOutside(t) {
        const out = t ? Status.outside(t, app.sessions) : null
        if (!out || !out.address) { toast.show("Its terminal isn't open."); return }
        Quickshell.execDetached(["hyprctl", "dispatch", `hl.dsp.focus({window="address:${out.address}"})`])
    }
    // The task's session in a terminal of its own (resumed there), for what the window doesn't do
    function terminal(t) {
        if (!t) return
        if (!t.session) { toast.show("#" + (t.number || "") + " has no session yet: Do task or Create plan starts one."); return }
        cli.run(["terminal", "--json", t.id], (d, err) => d ? toast.show("#" + d.number + " in a terminal") : toast.show(err, { danger: true }))
    }

    // The accounts and the project's default, read on opening a task
    function readAccount() {
        const t = app.openTask
        if (!t) return
        cli.run(["folder", "--json", t.list_id], d => {
            if (!app.openTask || app.openTask.id !== t.id) return
            accounts = d && d.accounts ? d.accounts : []
            account = d && d.account && accounts.indexOf(d.account) >= 0 ? d.account : (accounts[0] || "")
        })
    }
    function pickAccount() {
        accountMenu.open(page.accountAnchor, accounts.map(n => ({ text: n, act: n, glyph: n === account ? "check" : "bot" })))
    }

    // Try (#3913): what the open task's worktree has to try, read on opening it and when a turn ends
    function readTrial() {
        const t = app.openTask
        if (!t) return
        cli.run(["try", "--list", "--json", t.id], d => { if (app.openTask && app.openTask.id === t.id) trial = d ? d.targets : [] })
    }
    // The open task's (t on its page), or a row's (#4066: Try on a Needs you row whose branch waits to land), whose
    // targets are read first and whose menu opens under the row's button
    function tryIt(task, anchor) {
        const t = task || app.openTask
        if (!t) return
        if (task && !(app.openTask && app.openTask.id === task.id)) {
            const place = tryMenu.hold(anchor)      // the row may be made anew before the answer (#6122)
            cli.run(["try", "--list", "--json", t.id], (d, err) => d ? pick(t, d.targets, place) : toast.show(err, { danger: true }))
            return
        }
        pick(t, trial, page.tryAnchor)
    }
    function pick(t, targets, anchor) {
        if (!targets.length) { toast.show("#" + t.number + " has nothing to try: its worktree changes nothing yet, or only documentation."); return }
        if (targets.length === 1 && targets[0].ready) { tryTarget(targets[0].id, t); return }
        tryTask = t
        tryMenu.open(anchor, targets.map(x => ({ text: x.label + (x.ready ? "" : " (later)"), act: x.id,
                                                 glyph: x.kind === "terminal" ? "square-terminal" : x.kind === "sandbox" ? "monitor" : "app-window" })))
    }
    property var tryTask: null          // the task whose Try menu is open
    function tryTarget(id, task) {
        const t = task || app.openTask
        cli.run(["try", "--json", t.id, id], (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            toast.show(d.opened ? d.label + " from #" + d.number + "'s worktree" : d.label + " of #" + d.number + " is open already")
        })
    }

    // Land (#4066): the button of a task whose branch waits to land, on its Needs you row and its page. The run ended
    // without asking; this lands the branch in its checkout's branch, as tasks_land does, and leaves the task Ready
    // for your Done (`tasks land --ready`). A conflict goes to its session, which resolves it and lands.
    property string landingId: ""
    // repo: which of its branches, for a task with worktrees in several repos (#4212); "" is the first that waits
    function land(task, repo) {
        const t = task || app.openTask
        if (!t || landingId) return
        landingId = t.id
        const many = Status.lands(t)
        const which = repo || (many.length > 1 ? many[0].repo : "")
        cli.run(["land", "--json", "--ready"].concat(which ? ["--repo", which] : []).concat([t.id]), (d, err) => {
            landingId = ""
            if (!d) { toast.show(err, { danger: true }); return }
            app.load()
            toast.show(d.landed ? "#" + d.number + " landed in " + d.base + (many.length > 1 ? " of " + d.repo : "") + ": " + d.commits.length
                                  + (d.commits.length === 1 ? " commit" : " commits") + ", in Review for your Done"
                                : d.reason, { duration: 6000 })
        })
    }

    AppMenu {
        id: accountMenu
        c: root.c
        title: "Claude account"
        onPicked: item => root.account = item.act
    }
    AppMenu {
        id: tryMenu
        c: root.c
        title: "Try"
        gone: !!root.tryTask && Status.gone([root.tryTask], root.app.tasks)
        onPicked: item => root.tryTarget(item.act, root.tryTask)
    }
}
