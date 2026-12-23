import QtQuick
import qs.kit

// The open task's priority, from its place on the page (#3881)
AppMenu {
    id: menu
    required property var app           // the window: openTask, keysBack()
    required property var edits         // TaskEdits
    readonly property string now: app.openTask ? app.openTask.priority || "normal" : "normal"
    title: "Priority"
    menuWidth: 220
    function choose(anchor) {
        open(anchor, [["High", "flag"], ["Normal", "minus"], ["Low", "arrow-down"]].map(p => {
            const id = p[0].toLowerCase()
            return { text: p[0], id: id, glyph: p[1], detail: id === now ? "now" : "" }
        }))
    }
    onPicked: item => { if (app.openTask && item.id !== now) edits.save(app.openTask, { priority: item.id }) }
    onClosed: app.keysBack()
}
