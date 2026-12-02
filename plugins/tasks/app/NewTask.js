.pragma library

// Shared with Companion's page as it is (config/companion/lib/sharedjs.py, #4198).
// A new task's due and the cli.py call that adds it (#3911). Pure, so lib/new_task_test.py runs it in node.

// The due a new task starts with: the day of the view it is made from when that view has one of its own (view.day),
// else today, without a time, so it shows in Today at once. The prompt can change it or take it away before it is
// added. Only the window's: `tasks add` and Claude's tasks_add keep no due unless one is given.
function due(view, today) {
    const day = (view && view.day) || today || ""
    return day ? { day: day, time: "" } : null
}

// cli.py add --stdin: the title and the due as JSON, so a title that starts with "--" is no option and the day and
// time go as the two fields they are (when.at); inside a task the list is the task's, which --parent gives
function args(parentId) {
    return ["add", "--json", "--stdin"].concat(parentId ? ["--parent", parentId] : [])
}
// note: an Inbox message's text, for a task made from it (#3955)
function input(title, listId, due, note) {
    const d = { title: title, list: listId || "", day: due ? due.day : "", time: due ? due.time || "" : "" }
    if (note) d.note = note
    return JSON.stringify(d)
}
