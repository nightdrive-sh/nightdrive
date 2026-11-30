import QtQuick
import Quickshell

// A new task from an Inbox message (#3955): Inbox's Make a task runs `tasks new --inbox ID`, which comes here
// (TasksIpc, JumpMenu). The message is read with the core's `nightdrive inbox show`, this checkout's own as the
// sessions script is: its title for the task's, its text for the note and its pictures for New task's row of pasted
// ones (NewTaskPrompt), which copies them into Tasks' own folder, so Esc takes the copies back and Add attaches them
// as it does a pasted one. Once the task is added the message gets its number, its #N chip in Inbox, and goes to the
// archive too when New task's Archive it was on.
Item {
    id: root
    property var toast: null

    Cli { id: inbox; helper: Quickshell.shellDir + "/../../../config/inbox/cli.py" }
    function fail(err) { if (toast) toast.show(err.replace(/^inbox: /, ""), { danger: true }) }

    // then(draft): {id, title, note, pictures: [path]}
    function load(id, then) {
        inbox.run(["show", "--json", id], (m, err) => {
            if (!m) return fail(err || "No Inbox message " + id)
            then({ id: m.id, title: m.title || "", note: m.body || "",
                   pictures: (m.attachments || []).filter(f => f.path && /^image\//.test(f.type || "")).map(f => f.path) })
        })
    }
    // The task's number to the message; archived when asked
    function made(id, number, archive) {
        inbox.run(["made", "--json", id, String(number)].concat(archive ? ["--archive"] : []),
                  (d, err) => { if (!d) fail(err) })
    }
}
