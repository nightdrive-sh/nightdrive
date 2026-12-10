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
                                        //    args (instead of a snapshot: the cli.py command that undoes it, Seen's, #4941) }]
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

    // The newest change, or the one the toast's Undo names
    function undo(which) {
        const step = which || steps[steps.length - 1]
        if (!step) { toast.show("Nothing to undo"); return }
        steps = steps.filter(s => s.sid !== step.sid)
        // A change that isn't a task's file (Seen, #4941) says the command that takes it back
        if (step.args) {
            cli.run(step.args, (d, err) => { app.load(); toast.show(d ? "Undone" : err, d ? {} : { danger: true }) })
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
