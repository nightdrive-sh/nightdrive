import QtQuick
import qs.kit
import "Status.js" as Status

// The open task's priority, from its place on the page (#3881)
AppMenu {
    id: menu
    required property var app           // the window: openTask, keysBack()
    required property var edits         // TaskEdits
    property string taskId: ""          // the one it was opened on: another may be the open one by the pick (#6122)
    readonly property var task: app.tasks.find(t => t.id === taskId) || null
    readonly property string now: task ? task.priority || "normal" : "normal"
    gone: taskId !== "" && !task
    title: "Priority"
    menuWidth: 220
    function choose(anchor) {
        if (!app.openTask) return
        taskId = app.openTask.id
        open(anchor, [["High", "flag"], ["Normal", "minus"], ["Low", "arrow-down"]].map(p => {
            const id = p[0].toLowerCase()
            return { text: p[0], id: id, glyph: p[1], detail: id === now ? "now" : "" }
        }))
    }
    onPicked: item => { if (task && item.id !== now) edits.save(task, { priority: item.id }) }
    onClosed: app.keysBack()
}
