import QtQuick
import Quickshell
import Quickshell.Io

// Ask Claude's conversations in windows of their own (#4502): a window per conversation (AskClaudeWindow), as many
// side by side as are opened. The toast's ⌘O moves its conversation into one (AskClaudeSession.detach); the history
// brings an open one forward (raise) rather than into the toast. The ids open are kept in the conversations' folder
// (windows.json), so after Quickshell's restart or reload the windows open again, and the toast doesn't take one back.
//   qs ipc call askClaudeWindows open ID    opens ID's window, or brings it forward: "ok", or "bad" for no such id
//   qs ipc call askClaudeWindows shown ID   "open" while ID has a window, else "closed" (ask-claude.d/notify.sh)
//   qs ipc call askClaudeWindows list       the ids with a window, one a line
//   qs ipc call askClaudeWindows send ID TEXT   a request there, as Enter in its field
Scope {
    id: m
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/nightdrive/ask"
    property var windows: []
    // windows.json's ids: those open now, and before a restart until they have opened again
    property var ids: []
    property bool leaving: false        // a reload destroys the windows: they stay in the list, to open again

    function kept(id) { return ids.indexOf(id) >= 0 }
    function find(id) { return windows.find(w => w.conversationId === id) || null }

    // text: what was written in the toast's field, which goes on in the window's
    function open(id, text) {
        if (!/^[0-9a-f-]{36}$/.test(id || "")) return false
        if (raise(id)) return true
        const w = maker.createObject(m, { conversationId: id, draft: text || "" })
        if (!w) return false
        windows = windows.concat([w])
        w.ending.connect(() => {
            if (m.leaving) return
            m.windows = m.windows.filter(x => x !== w)
            m.save()
        })
        save()
        return true
    }
    // The window brought up (hypr/window-raise.lua), found by its title among Quickshell's (TaskWindows.raise, kit/app.sh's app_raise)
    function raise(id) {
        const w = find(id)
        if (!w) return false
        Quickshell.execDetached(["sh", "-c",
            'a=$(hyprctl -j clients | jq -r --arg t "$1" \'[.[] | select(.class == "org.quickshell" and .title == $t)] | first | .address // empty\'); '
            + '[ -n "$a" ] && hyprctl dispatch "NIGHTDRIVE_RAISE(\\"address:$a\\")"', "sh", w.title])
        return true
    }

    function save() {
        ids = windows.map(w => w.conversationId)
        idsFile.setText(JSON.stringify(ids) + "\n")
    }
    FileView {
        id: idsFile
        path: m.stateDir + "/windows.json"
        blockLoading: true
        printErrors: false
        atomicWrites: true
    }
    Component.onCompleted: {
        let list = []
        try { list = JSON.parse(idsFile.text()) } catch (e) {}
        ids = Array.isArray(list) ? list.filter(id => /^[0-9a-f-]{36}$/.test(id)) : []
        for (const id of ids) open(id, "")
    }
    Component.onDestruction: leaving = true

    // Given as it opens (createObject): bound here, they came out undefined in the window (Tasks' TaskWindows)
    Component { id: maker; AskClaudeWindow {} }

    IpcHandler {
        target: "askClaudeWindows"
        function open(id: string): string { return m.open(id, "") ? "ok" : "bad" }
        function shown(id: string): string { return m.find(id) ? "open" : "closed" }
        function list(): string { return m.windows.map(w => w.conversationId).join("\n") }
        // A request in ID's window, as Enter in its field (a script's, a test's): "ok", "busy", or "closed" without one
        function send(id: string, text: string): string {
            const w = m.find(id)
            if (!w) return "closed"
            return w.conversation.busy ? "busy" : (w.send(text), "ok")
        }
    }
}
