import QtQuick
import Quickshell
import Quickshell.Io
import "SessionsKept.js" as Kept
import "Status.js" as Status

// What the window reads and when (#4197, split from shell.qml): every list (load), the sessions as the sessions bar has
// them, and the turns run inside Tasks. What is read is set on the window (tasks, lists, sessions, runs), which works
// out the views from it. The open task's conversation is PageReads'.
Item {
    id: reads
    required property var app           // shell.qml: tasks, lists, sessions, runs, opened, arranged, the view's picks
    required property var listCli       // load()'s own: a change that takes long, or never returns, doesn't hold it (#4642)
    required property var toast
    required property var viewKeep
    required property var reorder
    required property var runs          // TaskRuns: a trial read again when a turn ends

    // This checkout's own, not ~/.config's: a worktree of a branch runs beside the live desktop
    readonly property string sessionsScript: Quickshell.shellDir + "/../../../config/topbar/scripts/claude-sessions"
    property string sessionsText: ""    // their outputs as they came: a read the same as the last sets nothing
    property string runsText: ""
    property string loadedText: ""      // load()'s last output, as it came
    // A list made, renamed or brought back (ListEdits, UndoSteps) is picked once the window has read again
    property string keptList: ""
    // Changes shown before their command returns (TaskEdits' Done and a step's box, #4219): [{ to, at, written }]. A read
    // that comes meanwhile has the old state, so they are made on it too, until a read begun after the command returned
    // has come. Reads aren't let go for them: one whose command's return was lost stopped every later read (#4642)
    property var patches: []
    property int patience: 30000        // ms; a change not written by then shows as the files have it
    property bool listing: false        // a read of every list is on its way; again: one asked for meanwhile follows it
    property bool again: false

    function patched(tasks, ps) { return ps.reduce((ts, p) => ts.map(t => p.to[t.id] ? Object.assign({}, t, p.to[t.id]) : t), tasks) }
    // to: the tasks' new fields by their id; the rows and the page show them at once. Not a function: it would be of the
    // window the change was made in (TaskWindow), which may be gone by the next read. Answers the change, for settle()
    function patch(to) {
        const p = { to: to, at: Date.now(), written: false }
        app.tasks = patched(app.tasks, [p])
        patches = patches.concat([p])
        loadedText = ""                 // the window no longer shows that read as it came
        return p
    }
    // Its command returned: ok, the read its caller starts shows the change; failed, the tasks are read again as they are
    function settle(p, ok) {
        if (ok) { p.written = true; return }
        patches = patches.filter(x => x !== p)
        load()
    }

    function sessions() { readSessions.running = true }
    function pollRuns() { readRuns.running = true }

    // While a row or a project is dragged nothing read is set: new rows replace the dragged one under the pointer, which Qt
    // may give as its drop before the button is let go, or lose the drag (#4766). What came meanwhile is read once it is
    readonly property bool held: app.dragging
    onHeldChanged: if (!held) Qt.callLater(resume)     // after the drop, whose move then holds the read (reorder.busy)
    function resume() { if (again && !held && !listing) { again = false; load() } }

    // The window's first rows (#6050): the open tasks alone, read beside the first load() of them all, which takes three
    // times as long in a list kept for years. Until that one has come (whole), a view of done tasks shows as loading, and
    // what was asked for at the start (whenRead) waits, as it may be about a done task. Not after a reload, which goes back
    // to where the window was; nor when something was asked for: the list would only flash by
    function start() {
        const began = Date.now()
        startCli.run(["list", "--json", "--view", "start"], d => {
            if (!d || app.opened || app.waiting || viewKeep.reloaded) return
            app.tasks = d.tasks
            app.tasksAt = began
            app.lists = d.lists
            app.today = d.now.slice(0, 10)
            app.now = d.now
            open()
            startedOn = app.viewKey
        })
    }
    Cli { id: startCli }
    property string startedOn: ""       // the view the first rows opened on
    // All read: a done task whose session asks is in Needs you too (#3904), and wasn't among the first rows. Then the
    // window opens there after all, unless the user has moved
    function openAgain() {
        const first = app.sources[0]
        if (startedOn === "today:" && app.viewKey === startedOn && !app.openId && !app.keys && app.places.at <= 0
            && first && first.kind === "needs" && first.count > 0) app.pickSource(0)
        startedOn = ""
    }
    // The window opens on Needs you when something waits there, else Today (Jari, #3885); only the first read, and after
    // a reload on save the view it was on instead (ViewKeep, #4011)
    function open() {
        app.opened = true
        Qt.callLater(app.afterFirstRead)
        if (viewKeep.restore()) return
        const sources = app.sources
        if (sources.length && sources[0].kind === "needs" && sources[0].count > 0) { app.pickSource(0); return }
        const todayRow = sources.findIndex(x => x.kind === "today")
        if (todayRow >= 0) app.source = todayRow
    }

    function load() {
        if (reorder.busy) return            // its last move reads again
        if (held) { again = true; return }
        if (listing) { again = true; return }
        listing = true
        const began = Date.now()
        const written = patches.filter(p => p.written), moves = reorder.returned, keep = keptList    // what was so as it began
        listCli.run(["list", "--json", "--view", "all"], (d, err, text) => {
            listing = false
            if (held) { again = true; return }
            if (again) { again = false; load() }
            if (!d) { toast.show(err, { danger: true }); app.loadFailed = true; return }
            app.loadFailed = false
            if (reorder.busy || reorder.returned !== moves) return      // a move was written meanwhile: its own read has it
            patches = patches.filter(p => written.indexOf(p) < 0 && Date.now() - p.at < patience)
            // The same as the last read (a run's end, a file written back as it was): nothing to redo. A read
            // set anew works out every task's state and the rows again, 10–60 ms the window can't draw in: a
            // hitch in what is being typed (#3957)
            // now, the minute it was read, is apart: in the text, no read was the same but one within its minute (#5776)
            const rest = text.replace(d.now, "")
            if (rest === loadedText && app.opened && !app.arranged && !keep && d.now.slice(0, 10) === app.today) {
                if (cameDue(app.now, d.now)) app.now = d.now
                app.tasksAt = began
                return
            }
            loadedText = patches.length ? "" : rest
            // The view on show stays when the rows above it change (a project pinned, made or gone, here or on
            // another computer): its row is found again by what it is
            // Not on the first read: the view then is source's placeholder, which the first read picks itself
            const was = app.searching || !app.opened ? null : app.view
            // The picked task too: between the new tasks and the view found again, the rows may be another view's
            const pick = app.pickedId, at = app.current
            app.tasks = patched(d.tasks, patches)
            app.tasksAt = began             // after them: before, a task just added would be gone for a moment (#5913)
            app.lists = d.lists
            app.today = d.now.slice(0, 10)
            app.now = d.now
            app.arranged = null
            if (!app.whole) { app.whole = true; Qt.callLater(app.afterFirstRead) }
            if (!app.opened) { open(); return }
            if (keep) {
                const i = app.sources.findIndex(x => x.kind === "list" && x.id === keep)
                if (keptList === keep) keptList = ""
                if (i >= 0) { app.pickSource(i); return }
            }
            if (was && was.kind) app.refind(was)
            app.repick(pick, at)
            if (startedOn) openAgain()
        })
    }
    // Whether a due or a quick task's time passed between two minutes: only then does the later one change what shows
    // (Status.later, held; QuickData's rows)
    function cameDue(from, to) {
        return app.tasks.some(t => Status.later(t, from) !== Status.later(t, to))
            || app.quick.all.some(r => r.until > from && r.until <= to)
    }

    // A sync, Claude's tools or `tasks` in a terminal change the files: lib/watch.py says when (as the old window)
    Process {
        running: true
        command: ["python3", Quickshell.shellDir + "/../lib/watch.py"]
        stdout: SplitParser { onRead: reread.restart() }
    }
    Timer { id: reread; interval: 150; onTriggered: reads.load() }
    // The files' changes are read while hidden too (watch.py above), so a page opened over IPC finds a new task
    Timer { interval: 60000; running: app.reading; repeat: true; onTriggered: reads.load() }
    // The sessions, as the sessions bar reads them
    Process {
        id: readSessions
        // The sessions bar's own scan (Claude.qml keeps it every 4 s) while it is younger than 6 s, not a second
        // one: 0.27 s of a core each time (#3999). Without the bar running, this one scans
        command: [reads.sessionsScript.replace(/claude-sessions$/, "cached"), "claude-sessions", "6000", reads.sessionsScript]
        stdout: StdioCollector {}
        // Once it has exited, as its code tells whether Tasks answered it too (#5966)
        // Mostly the same as 4 s ago: then nothing is set. A new array, even an equal one, works out every
        // task's state, the sidebar and the rows again, up to 26 ms in which a key typed doesn't show (#3957)
        onExited: code => {
            const text = readSessions.stdout.text
            if (reads.held || (code === 0 && text === reads.sessionsText)) return    // held: the next one, in 4 s, sets it
            // A read that failed keeps the sessions as they were, as the runs' below: [] for 4 s put every
            // terminal's task in Needs you for a moment, and markSeen could take a wrong --last (#4769)
            const s = Kept.after(reads.app.sessions, text, code)
            if (!s || (code !== 0 && JSON.stringify(s) === JSON.stringify(reads.app.sessions))) return
            reads.sessionsText = code === 0 ? text : ""     // what shows is no scan's output: the next good one is set
            reads.app.sessions = s
        }
    }
    Timer { interval: 4000; running: app.reading; repeat: true; onTriggered: if (!readSessions.running) readSessions.running = true }
    // The turns run inside Tasks, a little more often: a running one's end shows soon. A turn that ended reads the
    // tasks again, for its last line
    Process {
        id: readRuns
        command: ["python3", Quickshell.shellDir + "/../lib/cli.py", "runs", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                // As the sessions' (above): only a change is set, which is seldom (#3957)
                if (reads.held || text === reads.runsText) return
                let r = {}
                try { r = JSON.parse(text) } catch (e) { return }
                reads.runsText = text
                const was = reads.app.runs
                const ended = Object.keys(r).some(k => (was[k] || {}).at !== r[k].at || (was[k] || {}).running !== r[k].running)
                reads.app.runs = r
                reads.runs.runsRead(r)
                if (ended) { reads.load(); reads.app.readThread(); reads.runs.readTrial() }
            }
        }
    }
    Timer { interval: 2000; running: app.reading; repeat: true; triggeredOnStart: true; onTriggered: if (!readRuns.running) readRuns.running = true }
}
