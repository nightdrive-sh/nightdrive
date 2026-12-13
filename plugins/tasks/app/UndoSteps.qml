import QtQuick

// The window's changes, newest last, for ⌘Z and the toast's Undo (#3874): every change goes through lib/cli.py, which
// answers with a snapshot's id (`undo`), and `cli.py restore` puts back what that change changed, refused once the task
// has changed since. So a change made here is undone as Claude's tools undo theirs. ⌘Z goes back through them in the
// order made, the toast's Undo takes back the one it names.
QtObject {
    id: root
    required property var app           // the window: load(), keepList()
    required property var cli
    required property var toast
    property var steps: []              // [{ sid, sids (several tasks' at once, Marks), id (the task's), list (a list's id, for ListEdits),
                                        //    batch (instead of a snapshot: the cli.py commands that undo it, Seen's, #4941) }]
    readonly property int depth: 20

    // A step to keep; said: the toast's words, with its Undo (none: a move, which the rows show by themselves)
    function push(step, said) {
        if (!step.sid) return
        steps = steps.concat([step]).slice(-depth)
        if (said) toast.show(said, { action: "Undo", run: () => undo(step) })
    }

    // cli.py's answer to a change: kept for ⌘Z, the words in the toast, the tasks read again. False when it failed
    function took(d, err, words) {
        if (!d) { toast.show(err, { danger: true }); return false }
        push({ sid: d.undo || "", id: d.id || "", list: "" }, words(d))
        app.load()
        return true
    }

    // ⌘Z pressed while cli.py still has changes to answer: a change's step is kept only once it has answered, so ⌘Z
    // right after a drop would undo the change before it, or nothing (#5061). It waits for the commands given before
    // it, not for those after (a change made meanwhile, which it must not undo), and each press for its own:
    // waits holds, for each press, how many of them are still to answer. AppCli says answered after their then().
    property var waits: []
    readonly property Connections settled: Connections {
        target: root.cli
        function onAnswered() {
            const left = root.waits.map(n => n - 1)
            root.waits = left.filter(n => n > 0)
            for (const n of left) if (n <= 0) root.undoNow(null)
        }
    }

    // The newest change, or the one the toast's Undo names
    function undo(which) {
        const before = cli.queue.length + (cli.job ? 1 : 0)
        if (!which && before > 0) { waits = waits.concat([before]); return }
        undoNow(which)
    }
    function undoNow(which) {
        const step = which || steps[steps.length - 1]
        if (!step) { toast.show("Nothing to undo"); return }
        steps = steps.filter(s => s.sid !== step.sid)
        // A change that isn't a task's file (Seen, #4941) says the commands that take it back, one batch
        if (step.batch) {
            cli.run(["batch", "--json"], (d, err) => {
                const failed = !d ? err : ((d.results || []).find(r => r && r.error) || {}).error || ""
                app.load()
                toast.show(failed || "Undone", failed ? { danger: true } : {})
            }, JSON.stringify(step.batch))
            return
        }
        // A change to several marked tasks (#3928) is one step: each snapshot restored, the newest first, in one `cli.py
        // batch` (#4940), the toast once
        const sids = step.sids || [step.sid]
        const turn = sids.length > 1 ? working.begin("Undoing " + sids.length + " changes…") : -1
        cli.run(["batch", "--json"], (d, err) => {
            const res = d && d.results || []
            const failed = !d ? err : (res.find(r => r.error) || {}).error || ""
            working.end(turn)
            if (!failed && step.list) app.keepList(step.list)
            app.load()
            toast.show(failed || "Undone", failed ? { danger: true } : {})
        }, JSON.stringify(sids.slice().reverse().map(sid => ["restore", sid])))
    }
    readonly property Working working: Working { toast: root.toast }
}
