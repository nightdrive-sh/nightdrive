import QtQuick
import Quickshell
import qs.kit
import "NewTask.js" as NewTask
import "Status.js" as Status

// The changes to a task that aren't Claude's (#3874): its title, note, checkboxes, due and priority (DuePanel), Later,
// done, the trash and a new task, each through lib/cli.py as Claude's tools and the `tasks` command change them, so the
// rules are in one place. Every one answers with an Undo in the toast and a step for ⌘Z (UndoSteps).
QtObject {
    id: edits
    required property var app           // the window: load(), open(), openId, openTask, view
    required property var cli
    required property var toast
    required property var undos         // UndoSteps
    required property var ask           // AppPrompt (shell.qml): a title asked for
    required property var askNew        // the same for a new task, with Add, Add and do and Add and open under it
    property var confirm: null          // DoneAsk: Done on a task with open tasks inside asks first (#4084)

    function done(d, err, words) { return undos.took(d, err, words) }
    function num(t) { return "#" + (t.number || "") }
    // When a change was made, as cli.py will say it: not the window's now, which stays until something comes due (Reads)
    function minute() { return Qt.formatDateTime(new Date(), "yyyy-MM-dd'T'HH:mm") }
    // A due about to change: the list's picked row goes to the task taking its place, and the list doesn't scroll after
    // it (ListKeys.dueLeaves, #4939). A task's own window passes it to the main one
    function dueLeaves(ts) { if (app.dueLeaves) app.dueLeaves(ts) }

    // The bottom bar takes the runs of tasks marked done off at the press, not when it next looks (Claude.qml, #5871):
    // call "tasksDone" as the command starts, "tasksSettled" once it has answered, also when it failed
    function tellBar(call, ts) {
        const numbers = ts.map(t => t.number).filter(n => n > 0).join(",")
        if (numbers) Quickshell.execDetached(["qs", "ipc", "call", "claude", call, numbers])
    }

    function rename(t) {
        if (!t) return
        ask.open("Rename " + num(t), "", t.title, title =>
            cli.run(["edit", "--json", "--title=" + title, t.id], (d, err) => done(d, err, () => "Renamed " + num(t))), "Save")
    }

    // Done, or open again (Done's rows). A task with open tasks inside asks first, as Done marks them done too
    // (--with-inner, #4084); after() runs once it goes ahead (the page closes), not on the question's Cancel. Steps of
    // the user's own not ticked (#4205) ask before that, and yes ticks them in the same change (--steps-done). First of
    // all, what still waits (#4303): its run's files uncommitted, its commits not landed (#4700) or the task's
    // waiting; yes gives --anyway
    function toggleDone(t, after) {
        if (!t) return
        const inside = t.done ? [] : Status.openInside(t, app.tasks)
        const todo = Status.openSteps(t)
        const held = t.done ? [] : Status.waitsStill(t)
        const go = () => {
            // Shown at once (#4219): the command and the read after it take ~0.6 s, which the button seemed to ignore
            const when = t.done ? null : minute(), to = {}
            for (const x of [t].concat(inside)) to[x.id] = { done: !t.done, completed: when }
            if (todo.length) to[t.id].steps = tickAll(t.steps, when)
            const shown = app.patchTasks(to), all = [t].concat(inside)
            if (!t.done) tellBar("tasksDone", all)
            cli.run([t.done ? "undone" : "done", "--json"].concat(inside.length ? ["--with-inner"] : [],
                                                                   todo.length ? ["--steps-done"] : [], held.length ? ["--anyway"] : [], [t.id]),
                    (d, err) => {
                        tellBar("tasksSettled", all)
                        settled(shown, d) && done(d, err, r => (t.done ? "Opened " : "Done: ") + num(t)
                                                   + (inside.length ? " and " + tasksInside(inside.length) : "")
                                                   + (r && r.next ? " · it repeats: #" + r.next + " is next" : ""))   // #4181
                    })
            if (after) after()
        }
        const then = () => inside.length ? askInside(num(t) + " has " + inside.length + " open task" + (inside.length === 1 ? "" : "s") + " inside", inside, go, t)
                                         : go()
        const steps = () => todo.length && confirm ? askSteps(num(t) + " waits", todo, then) : then()
        if (held.length && confirm) askWaits(num(t) + " still waits", held, steps)
        else steps()
    }
    // "#4302 still waits: 2 files uncommitted in ~/Projects/x. Done anyway?" (#4303)
    function askWaits(who, held, then) {
        confirm.ask(who + ": " + held.join("; ") + ". Done anyway?",
                    "Claude said it is done, but this isn't yet: Done leaves it as it is.", then, "Done anyway")
    }
    // "1 step not ticked: Update the Hub. Done?" Yes ticks them and goes on to Done (#4205)
    function askSteps(who, todo, then) {
        const names = todo.slice(0, 3).map(s => s.text).join("; ") + (todo.length > 3 ? " and " + (todo.length - 3) + " more" : "")
        confirm.ask((todo.length === 1 ? "1 step" : todo.length + " steps") + " not ticked: " + names + ". Done?",
                    who + " for " + (todo.length === 1 ? "this step" : "these steps") + " of yours: yes ticks "
                    + (todo.length === 1 ? "it" : "them") + " with the Done, and Undo puts it all back.",
                    then, todo.length === 1 ? "Done it" : "Done them")
    }
    // A step ticked or opened again on the task's page (UserSteps); k from 0. Named by its id, as a session may have
    // removed one before it since the read (#4765); one from before ids by its place
    function tickStep(t, k, on) {
        const step = ((t || {}).steps || [])[k]
        if (!step) return
        const when = on ? minute() : ""
        const shown = app.patchTasks({ [t.id]: { steps: (t.steps || []).map((s, i) => i === k ? Object.assign({}, s, { done: when }) : s) } })
        cli.run(["step", "--json", on ? "--tick" : "--untick", step.id || String(k + 1), t.id],
                (d, err) => settled(shown, d) && done(d, err, () => (on ? "Ticked a step of " : "Unticked a step of ") + num(t)))
    }
    // The command of a change shown before it (app.patchTasks, #4219) has returned; a failure reads the tasks as they
    // are, and its toast says why
    function settled(shown, d) { app.settled(shown, !!d); return true }
    function tickAll(steps, when) { return (steps || []).map(s => s.done ? s : Object.assign({}, s, { done: when })) }
    // The ready task's own step (#4121): a plan ready is accepted (`tasks accept`: it stays open as an effort, out of
    // Needs you), anything else done as toggleDone. The row's and page's button and Ctrl+D on one task
    function finish(t, after) {
        if (t && Status.planReady(t, (app.states || {})[t.id] || {})) accept(t)
        else toggleDone(t, after)
    }
    // Seen (#4941): a reply, or a turn that broke off, acknowledged without touching the task (it stays open, its due as
    // it is): out of Needs you until the run's next turn, as its page opened does to a reply. ts: a task or the marked
    // ones (those Seen can take out), one batch and one step. Shown at once; its Undo (the toast's, ⌘Z) takes away the
    // marks it made (cli.py seen --clear --at), not a snapshot, as the tasks' files aren't changed, nor a newer mark
    function acknowledge(ts) {
        ts = (Array.isArray(ts) ? ts : [ts]).filter(t => t && Status.seeable(t, (app.states || {})[t.id] || {}, app.now || ""))
        if (!ts.length) return
        const last = t => ((app.states || {})[t.id] || {}).last || ""
        const to = {}
        for (const t of ts) to[t.id] = { seen: { last: last(t), at: Date.now() } }
        const shown = app.patchTasks(to)
        cli.run(["batch", "--json"], (d, err) => {
            const res = d && d.results || []
            const marked = res.filter(r => r && r.id && r.seen)
            const failed = !d ? err : (res.find(r => r && r.error) || {}).error || ""
            settled(shown, !failed)
            if (marked.length)
                undos.push({ sid: "seen:" + marked.map(r => r.id).join(",") + ":" + Date.now(), id: "", list: "",
                             batch: marked.map(r => ["seen", "--clear", "--at=" + r.seen.at, r.id]) },
                           failed ? "" : "Seen: " + (marked.length === 1 ? num(marked[0]) + " is" : marked.length + " tasks are")
                                         + " out of Needs you until the next reply")
            if (failed) toast.show(failed, { danger: true })
            app.load()
        }, JSON.stringify(ts.map(t => ["seen", "--last=" + last(t), t.id])))
    }
    function accept(t) {
        cli.run(["accept", "--json", t.id], (d, err) => done(d, err, () => "Plan accepted: " + num(t)))
    }
    function tasksInside(n) { return n === 1 ? "its 1 task inside" : "its " + n + " tasks inside" }
    // The question, with the first of them by name; without one (a window that has none) it goes ahead. One deeper
    // than top's own (#4403) says which of top's it is in, the row its page shows with that count (InnerList)
    function askInside(question, inside, go, top) {
        if (!confirm) { go(); return }
        const where = t => {
            const up = top && t.parent !== top.id ? app.tasks.find(x => x.id === t.parent) : null
            return up ? " (in " + num(up) + ")" : ""
        }
        const names = inside.slice(0, 3).map(t => num(t) + " " + t.title + where(t)).join(", ")
        const more = inside.length > 3 ? " and " + (inside.length - 3) + " more" : ""
        confirm.ask(question, "Done marks " + (inside.length === 1 ? "it" : "them") + " done too: " + names + more
                    + ". Undo puts them all back.", go)
    }

    // The list's marked tasks (Marks, #3928): Ctrl+D marks the open ones done, or opens them all again when all are done;
    // d moves them to the trash. All in one `cli.py batch`, then one toast and one step for ⌘Z (each). Those with
    // open tasks inside ask first, as toggleDone; a marked one inside another marked one goes with it (#4084)
    function toggleDoneAll(ts) {
        const open = ts.filter(t => !t.done)
        if (!open.length) {
            each(ts, "undone", n => "Opened " + n, patchOf(ts, { done: false, completed: "" }), n => "Opening " + n + "…")
            return
        }
        const plan = Status.doneMarked(open, app.tasks), tops = plan.tops, extra = plan.extra
        // Their steps of yours not ticked (#4205): one question for them all, before the one about tasks inside
        const todo = [].concat.apply([], open.map(t => Status.openSteps(t).map(s => ({ text: num(t) + " " + s.text }))))
        // What still waits on them (#4303): one question for them all, first
        const held = [].concat.apply([], open.map(t => Status.waitsStill(t).map(w => num(t) + ": " + w)))
        // Those inside the marked ones go too (extra), as Done marks them
        const all = tops.concat(open.filter(t => tops.indexOf(t) < 0), extra)
        const go = () => {
            tellBar("tasksDone", all)
            each(tops, ["done"].concat(plan.withInner ? ["--with-inner"] : [], todo.length ? ["--steps-done"] : [],
                                       held.length ? ["--anyway"] : []),
                 n => "Done: " + n,
                 patchOf(tops, { done: true, completed: minute() }),
                 n => "Marking " + n + " done…", () => tellBar("tasksSettled", all))
        }
        const then = () => extra.length ? askInside((extra.length === 1 ? "1 task" : extra.length + " tasks") + " inside these are still open", extra, go)
                                        : go()
        const steps = () => todo.length && confirm ? askSteps("These tasks wait", todo, then) : then()
        if (held.length && confirm) askWaits("These tasks still wait", held, steps)
        else steps()
    }
    function trashAll(ts) { each(ts, "trash", n => n + " to the trash", null, n => "Moving " + n + " to the trash…") }
    // { id: fields } giving each of ts the same new fields, for each()'s to
    function patchOf(ts, fields) { const to = {}; for (const t of ts) to[t.id] = fields; return to }
    // verb: the command, or the command and its options (["edit", "--kind", "bug"]), or a function giving them for a
    // task (setDueAll: each keeps its own time). to: the tasks' new fields by id, shown at once (app.patchTasks, #4219);
    // going: the toast's words while it is at work, past half a second (Working). One `cli.py batch` for them all
    // (#4940): a cli.py for each, one after another, each reading every task, took ~11 s for 30 with nothing on show.
    // Each change is still its own in it, so one that fails leaves the others done, and the toast names it
    // answered: called once the command has, whatever it said
    function each(ts, verb, words, to, going, answered) {
        if (!ts.length) return
        const shown = to ? app.patchTasks(to) : null
        const n = k => k + (k === 1 ? " task" : " tasks")
        const turn = going ? working.begin(going(n(ts.length))) : -1
        const argv = ts.map(t => [].concat(typeof verb === "function" ? verb(t) : verb, [t.id]))
        cli.run(["batch", "--json"], (d, err) => {
            if (answered) answered()
            const res = d && d.results || [], sids = [], failed = []
            let carried = 0
            ts.forEach((t, i) => {
                const r = res[i] || { error: err || "No answer" }
                if (r.error) { failed.push(num(t) + ": " + r.error); return }
                if (r.undo) sids.push(r.undo)
                if (r.carried) carried += r.carried
                if (verb === "trash" && app.openId === t.id) app.openId = ""
            })
            // A failure reads the tasks as they are: the rows shown moved go back where they are
            if (shown) app.settled(shown, !failed.length)
            const said = words(n(sids.length)) + along(carried)
            if (sids.length) undos.push({ sid: sids[0], sids: sids, id: "", list: "" }, failed.length ? "" : said)
            if (failed.length) toast.show((sids.length ? said + ". " : "") + failed.join("; "), { danger: true })
            working.end(turn)
            app.marks.clear()
            app.load()
        }, JSON.stringify(argv))
    }
    readonly property Working working: Working { toast: edits.toast }

    // A task inside another dragged to another place on its page (InnerList, #4095): where is --before or --after a
    // task inside the same one. The page shows the move already, so no toast, as Reorder's; ⌘Z takes it back
    // failed: the page's, which puts the order back. The reads wait for it as for Reorder's, else one begun before it was
    // written would show the old order for a moment
    function moveInside(t, where, failed) {
        if (!t) return
        const mover = app.mover
        mover.begin()
        cli.run(["move", "--json"].concat(where).concat(["--", t.id]), (d, err) => {
            const ok = done(d, err, () => "")
            mover.settle()
            if (!ok && failed) failed()
        })
    }

    function trash(t) {
        if (!t) return
        cli.run(["trash", "--json", t.id], (d, err) => {
            if (d && app.openId === t.id) app.openId = ""
            done(d, err, () => num(t) + " to the trash")
        })
    }

    // A new task in a list (its id), or inside a task (parentId); neither: the list a task goes in when none is named.
    // ⏎ adds it; ⇧⏎ adds it and starts Do task at once, as ⇧⏎ in the list does (#3922), the list staying on show; ⌃⇧⏎
    // adds it and opens its page, to write its note (#4100). It
    // starts due today, or on the view's own day (NewTask.due, #3911); the prompt changes it or takes it away
    // draft: an Inbox message's (InboxDraft, #3955), its text the note; once added, the message gets the number.
    // Text dropped in (TextDrop, #4274) is a draft without an id: its first line the title, the rest the note
    property var target: null           // where the one being typed goes
    // What isn't a task yet, for the disk (ViewKeep, #5048): the one being typed, those on their way, and those to be
    // asked again, one at a time as the question is free: the last window's, and adds that failed
    property var sending: []
    property var toAsk: []
    readonly property var unadded: {
        const typed = askNew.typed ? [Object.assign({ target: target }, askNew.typed)] : []
        const all = typed.concat(toAsk, sending)
        return all.length ? all : null
    }
    function addAgain(list) {
        toAsk = toAsk.concat((list || []).map(k => !k.under ? k : Object.assign({}, k, { under: false,
            hint: "Tasks closed as this was being added: look whether it is here already." })))
        askNext()
    }
    function askNext() {
        if (!toAsk.length || askNew.shown) return
        const k = toAsk[0], t = k.target || {}
        toAsk = toAsk.slice(1)
        // The task it was to go inside is gone: a task of its own, rather than nowhere
        add(app.tasks.some(x => x.id === t.parentId) ? t.parentId : "", t.listId, t.listName, k)
        askNew.setDue(k.due)
    }
    readonly property Connections asked: Connections { target: edits.askNew; function onClosed() { Qt.callLater(edits.askNext) } }
    function add(parentId, listId, listName, draft) {
        const to = { parentId: parentId || "", listId: listId || "", listName: listName || "" }
        const where = parentId ? "A task inside " + num(app.tasks.find(x => x.id === parentId) || {}) : listName ? "New task in " + listName : "New task"
        const run = (title, due, pics, then) => {
            const under = Object.assign({ target: to, under: true }, askNew.taken)
            sending = sending.concat([under])
            cli.run(NewTask.args(parentId), (d, err) => {
                sending = sending.filter(s => s !== under)
                // Not added: asked again as it was, with why
                if (!d) {
                    toAsk = toAsk.concat([Object.assign({}, under, { under: false, hint: err })])
                    if (askNew.shown) toast.show(err, { danger: true })     // another is being typed: after that one
                    askNext()
                    return
                }
                if (!done(d, err, r => "Added #" + r.number)) return
                if (draft && draft.id) app.inbox.made(draft.id, d.number, under.archive)
                if (pics.length) attachPasted(d, pics, then)
                else if (then) then(d)
            }, NewTask.input(title, parentId ? "" : listId, due, draft ? draft.note : ""))
        }
        const opened = askNew.open(where, NewTask.due(app.view, app.today), (title, due, pics) => run(title, due, pics || []),
                    (title, due, pics) => run(title, due, pics || [], t => app.work.start("do", t, true)), draft,
                    (title, due, pics) => run(title, due, pics || [], t => openAdded(t)))
        if (opened) target = to             // not when one being typed stayed open in its place
    }
    // The page of a task just added: the window has it only once its tasks are read again (took's load), and a
    // TaskWindow with an openId it doesn't know closes, so it opens when it is there
    property string adding: ""
    property var opened: null           // then() of the one asked for: its page is open
    function openAdded(t, then) { adding = t.id; opened = then || null; openAdding() }
    function openAdding() {
        const t = adding ? app.tasks.find(x => x.id === adding) : null
        if (!t) return
        const then = opened
        adding = ""
        opened = null
        app.open(t)
        if (then) then()
    }
    readonly property Connections reread: Connections {
        target: edits.app
        function onTasksChanged() { edits.openAdding() }
    }
    // The pictures pasted in New task (#3937): attached to the task it added, then out of Tasks' own folder; before
    // Add and do starts, so its session finds them among the attachments
    function attachPasted(t, pics, then) {
        cli.run(["attach", "--json", "--", t.id].concat(pics), (d, err) => {
            if (d) cli.run(["unpaste", "--json", "--"].concat(pics), () => {})
            else toast.show(err, { danger: true })
            if (then) then(t)
        })
    }

    function copyNumber(t) {
        if (!t || !t.number) return
        Quickshell.execDetached(["wl-copy", "--", num(t)])
        toast.show("Copied " + num(t))
    }
    // c: the note as written (Markdown), as the old window's c and its copy button
    function copyNote(t) {
        if (!t) return
        if (!t.note) { toast.show(num(t) + " has no note to copy"); return }
        Quickshell.execDetached(["wl-copy", "--", t.note])
        toast.show("Copied the note of " + num(t))
    }

    // The note saved by its editor (NoteWrite, `tasks note write`, #5003): shown so at once, as a read begun before the
    // save would put the old note back in the editor
    function noteWritten(id, text) { app.settled(app.patchTasks({ [id]: { note: text } }), true) }
    // Written in and left: the files named in it that weren't before are the user's given (`tasks note given`, #4624)
    function noteGiven(id, before, text) {
        cli.run(["note", "--json", "given", id], (d, err) => { if (!d) toast.show(err, { danger: true }) },
                JSON.stringify({ before: before, text: text }))
    }

    // DuePanel's fields that were changed, as the old window's editor sent them (cli.py edit --stdin): day and time as
    // typed, which lib/when.py reads; priority high, normal or low
    function save(t, changes, then) {
        if ("day" in changes || "time" in changes) dueLeaves([t])
        cli.run(["edit", "--json", "--stdin"], (d, err) => {
            const ok = done(d, err, r => "#" + (r.number || "") + (r.due ? ": due " + r.due_label : ": no due") + along(r.carried))
            if (then) then(ok, err)
        }, JSON.stringify(Object.assign({ id: t.id }, changes)))
    }

    // ! : high, or back to normal (a low one becomes high: the key says "this matters")
    function togglePriority(t) {
        if (!t) return
        const to = t.priority === "high" ? "normal" : "high"
        cli.run(["edit", "--json", "--priority", to, t.id],
                (d, err) => done(d, err, () => num(t) + (to === "high" ? " is high priority" : ": normal priority")))
    }

    // b: the task's type (KindMenu, #3898); "" takes it away. --kind= so an empty one is still a value
    function setKind(t, kind) {
        if (!t) return
        cli.run(["edit", "--json", "--kind=" + (kind || "none"), t.id],
                (d, err) => done(d, err, () => num(t) + (kind ? " is " + (kind === "idea" ? "an " : "a ") + kind : " has no type")))
    }
    // The task page's Don't wait (#4369): it waits for no other task, so a ready one is in Review now. --waits-for after
    // the id, as it takes the words after it
    function stopWaiting(t) {
        if (!t) return
        cli.run(["edit", "--json", t.id, "--waits-for"], (d, err) => done(d, err, () => num(t) + " waits for no other task"))
    }
    function setKindAll(ts, kind) {
        each(ts, ["edit", "--kind=" + (kind || "none")], n => n + (kind ? ": " + kind : ": no type"),
             patchOf(ts, { kind: kind || "" }), n => "Changing the type of " + n + "…")
    }

    // Later, as the notification's (cli.py snooze): an hour from now, or tomorrow for a task due on a day; until: a
    // due as `tasks` reads it (tomorrow, mon, +1h)
    function later(t, until) {
        if (!t) return
        if (t.done) { toast.show(num(t) + " is done."); return }
        dueLeaves([t])
        cli.run(["snooze", "--json"].concat(until ? ["--until", until] : []).concat([t.id]),
                (d, err) => done(d, err, r => "#" + (r.number || "") + " later: " + r.due_label + along(r.carried)))
    }

    // w on the marked tasks (#4098): DueMenu's or DuePopup's day for them all; a time typed in DuePopup for them all
    // too, else each keeps its own. null takes the due away
    // A due moved later takes the open tasks inside due before it along (lib/carry.py, #4209): the toast says how many
    function along(n) { return n ? " · +" + n + (n === 1 ? " task inside" : " tasks inside") : "" }

    // The rows show the new due at once (each's to): the list reacts as the key is pressed, and the read after the batch
    // brings the label as lib/when.py words it and the tasks inside carried along (#4940)
    function setDueAll(ts, due) {
        dueLeaves(ts)
        if (!due) {
            each(ts, ["edit", "--no-due"], n => n + ": no due", patchOf(ts, { due: "", due_label: "", overdue: false }),
                 n => "Moving " + n + "…")
            return
        }
        const timeOf = t => due.time || ((t.due || "").length > 10 ? t.due.slice(11, 16) : "")
        const to = {}
        for (const t of ts) {
            const time = timeOf(t)
            to[t.id] = { due: due.day + (time ? "T" + time : ""), overdue: due.day < app.today,
                         due_label: dayLabel(due.day, app.today) + (time ? " " + time : "") }
        }
        const when = t => { const time = timeOf(t); return ["edit", "--due=" + due.day + (time ? " " + time : "")] }
        each(ts, when, n => n + ": due " + dayLabel(due.day, app.today), to, n => "Moving " + n + "…")
    }

    // DueMenu's Repeat… (#4181): a rule as lib/repeat.py reads it (monthly:1, weekly:mon, yearly:12-24), "" stops it.
    // --repeat= so an empty one is still a value
    function setRepeat(t, rule, words) {
        cli.run(["edit", "--json", "--repeat=" + rule, t.id], (d, err) => done(d, err, () => num(t) + (rule ? ": " + words : " no longer repeats")))
    }

    function clearDue(t) {
        dueLeaves([t])
        cli.run(["edit", "--json", "--no-due", t.id], (d, err) => done(d, err, () => num(t) + ": no due"))
    }

    // A day's heading in Upcoming, the region's way, as the old window's: Today, Tomorrow, "Fri 4.12." this week
    function dayLabel(day, today) {
        const d = new Date(day + "T12:00"), now = new Date(today + "T12:00")
        const diff = Math.round((d - now) / 86400000)
        return diff === 0 ? "Today" : diff === 1 ? "Tomorrow"
             : Regional.dayName(d.getDay(), true) + " " + Regional.format(day, "day")
    }
}
