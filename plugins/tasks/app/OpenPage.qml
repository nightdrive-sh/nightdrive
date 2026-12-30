import QtQuick
import "Status.js" as Status

// The open task's page (TaskPage) with what its buttons do, for both windows that show one (#5776): the main window
// and a task's own (TaskWindow). What differs is theirs: where Back goes, and what a finished task closes.
TaskPage {
    id: page
    required property var app           // the window: openTask, openId, lines, readingId, tasks, states, sessions, looks,
                                        // now, quick, open(), openNumber(), askAbout(), keysBack()
    required property var edits         // TaskEdits
    required property var runs          // TaskRuns
    required property var talk          // TaskTalk
    required property var undos         // UndoSteps
    required property var dueMenu
    required property var kindMenu
    required property var priorityMenu
    property var finished: () => {}     // Done, once it went ahead: the page has nothing more to show

    task: app.openTask || ({})
    st: app.openTask && app.states[app.openTask.id] || ({ kind: "", last: "", address: "" })
    inner: app.openTask ? Status.children(app.openTask, app.tasks).tasks : []
    states: app.states
    tasks: app.tasks
    tasksAt: app.tasksAt
    now: app.now
    covered: app.panelled
    look: app.openTask ? app.looks[app.openTask.list_id] || ({}) : ({})
    onCopyNumber: edits.copyNumber(app.openTask)
    onOpenNumber: n => app.openNumber(n)

    // Its session
    lines: talk.outbox.merged(app.openId, app.lines)
    loading: app.readingId !== "" && app.readingId === app.openId
    outbox: talk.outbox
    startKind: runs.starting && runs.startId === app.openId ? runs.startKind : ""
    outside: app.openTask ? Status.outside(app.openTask, app.sessions) : null
    picksAccount: runs.picksAccount
    account: runs.account
    onPickAccount: runs.pickAccount()
    onWork: runs.start("do")
    onTerminal: runs.terminal(app.openTask)
    onShowOutside: runs.showOutside(app.openTask)
    onAsk: app.askAbout(app.openTask)
    onPermit: (allow, chosen, request) => talk.permit(allow, chosen, "", request)
    onSend: text => talk.send(text)
    onEdit: (old, text) => talk.edit(old, text)
    onRetry: line => talk.retry(line)
    onDiscard: line => talk.outbox.discard(app.openId, line)
    onLeaveField: app.keysBack()

    // Its branch
    trial: runs.trial
    landing: runs.landingId === app.openId && app.openId !== ""
    onTryIt: runs.tryIt()
    onLand: repo => runs.land(app.openTask, repo)

    // The task itself
    onSeen: edits.acknowledge(app.openTask)
    onToggleDone: { const t = app.openTask; edits.finish(t, () => { if (t && !t.done) finished() }) }
    onTickStep: (k, on) => edits.tickStep(app.openTask, k, on)
    onRunStep: k => {
        const step = ((app.openTask || {}).steps || [])[k]
        if (step) app.quick.run({ id: "step:" + app.openTask.id + ":" + (step.id || k + 1) }, page.toast)
    }
    onStopWaiting: edits.stopWaiting(app.openTask)
    onPickDue: anchor => dueMenu.open(anchor, app.openTask)
    onPickPriority: anchor => priorityMenu.choose(anchor)
    onPickKind: anchor => kindMenu.pick(anchor, app.openTask ? [app.openTask] : [])
    onLater: edits.later(app.openTask)
    onNoteWritten: (id, text) => edits.noteWritten(id, text)
    onNoteLeft: (id, before, text) => edits.noteGiven(id, before, text)

    // The tasks inside it, and those its session added
    onOpenTask: t => app.open(t)
    onCopyInner: t => edits.copyNumber(t)
    onDoInner: t => runs.start("do", t)
    onAddInside: edits.add(app.openTask.id, "", "")
    onMoveInside: (t, where, failed) => edits.moveInside(t, where, failed)
    onUndoAdded: sids => undos.undo({ sid: sids[0], sids: sids })
}
