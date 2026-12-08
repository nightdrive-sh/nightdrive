import QtQuick

// What Mail does to mail, one thing at a time, and ⌘Z (Ctrl+Z), which takes it back, newest first (Actions.qml). The
// rows leave the list before the files have moved (Reading.take), so the next d or ⌘Z may come before the first is
// done: in a queue, ⌘Z right after d takes back that d and not the step before it. Mail doesn't quit before it is
// through (Writing.composeEnded).
QtObject {
    id: steps
    required property var win

    property var jobs: []
    property bool working: false
    // job(next): calls next() once it is done
    function queue(job) {
        jobs = jobs.concat([job])
        if (!working) next()
    }
    function next() {
        working = jobs.length > 0
        if (!working) return
        const job = jobs[0]
        jobs = jobs.slice(1)
        let left = false
        const on = () => { if (!left) { left = true; next() } }
        try { job(on) } catch (e) { console.warn("Mail: " + e); on() }
    }

    // { text, undo(done) }: done("") once it has been taken back, done(why) if it couldn't be
    property var stack: []
    function push(step) { stack = stack.concat([step]).slice(-win.undoDepth) }
    function done(step) { push(step); win.say(step.text + "   ⌘Z undoes") }
    function undo() {
        queue(next => {
            if (!stack.length) { win.say("Nothing to undo"); next(); return }
            const step = stack[stack.length - 1]
            stack = stack.slice(0, -1)
            step.undo(why => {
                if (!why) win.say("Undone: " + step.text.toLowerCase())
                else {
                    // Once more, for what passes (a sync under way); then it goes, as what can't be undone would keep
                    // ⌘Z from the steps before it
                    if (!step.failed) push(Object.assign(step, { failed: true }))
                    win.say("Not undone: " + why, { danger: true })
                }
                win.reload(true)
                next()
            })
        })
    }
    // Several undos as one, in turn; after a failure the next ⌘Z does only those that failed
    function all(undos) {
        let left = undos
        return done => {
            const todo = left, failed = []
            let why = ""
            const go = i => {
                if (i === todo.length) { left = failed; done(why); return }
                todo[i](w => { if (w) { failed.push(todo[i]); why = why || w } go(i + 1) })
            }
            go(0)
        }
    }
}
