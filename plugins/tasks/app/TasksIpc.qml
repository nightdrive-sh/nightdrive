import QtQuick
import Quickshell.Io

// `qs ipc call tasks …`, which the `tasks` command and the launcher use. Split from shell.qml (#3932). An Item round
// it: the handler's own properties are its IPC, and app (a QVariant) can't be one.
Item {
    id: root
    required property var app           // shell.qml
    IpcHandler {
        target: "tasks"
        function refresh(): void { root.app.load() }
        function openSettings(): void {}
        // A task's page by its number, as a click on #N does
        function open(number: int): void { root.app.openNumber(number) }
        // A row of the sidebar by its name (Needs you, Running, Today, a project, Done)
        function pick(name: string): void {
            const i = root.app.sources.findIndex(s => s.name.toLowerCase() === name.toLowerCase())
            if (i >= 0) root.app.pickSource(i)
        }
        function back(): void { root.app.openId = "" }
        // `tasks new [LIST]`: a new task, in that project (its name or id) when there is one, else the one on show
        function newTask(list: string): void { root.app.jumper.newTask(list) }
        // `tasks search WORDS`: the search with these words, as / and typing them would
        function search(words: string): void { root.app.openSearch(words) }
    }
}
