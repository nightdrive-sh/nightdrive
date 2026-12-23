import QtQuick
import Quickshell.Io

// `nightmail sync` asks for a reload once new mail is indexed; `nightmail new` opens an empty message, or one with files.
// Apart from shell.qml: what `nightmail` and the notifications ask of the open Mail, over IPC.
// The handler takes only what it can pass over IPC, so what it acts on lives on this object around it.
QtObject {
    id: root
    required property var win
    required property var writer        // Writing.qml
    required property var fetchWatch
    readonly property IpcHandler handler: IpcHandler {
        target: "mail"
        function refresh(): void { root.win.sorter.load(); root.win.reload(true) }
        // `nightmail note add`, `edit`, `delete`
        function notes(): void { root.win.notes.load() }
        // `nightmail signature ACCOUNT --set`: the accounts again, with their signatures
        function reloadAccounts(): void { root.win.reloadAccounts() }
        // A search, as typed in the list's field (for tests: `qs ipc call mail search WORDS`, "" clears it)
        function search(text: string): void { root.win.search.text = text; root.win.searchAgain() }
        // Claude shown or hidden, and a line to it as its field sends it (tests)
        function claude(shown: bool): void { root.win.showClaude(shown) }
        function ask(text: string): void { root.win.askClaude(text) }
        // A fetch has started (`nightmail fetching`, from its fetch())
        function fetching(): void { root.fetchWatch.check() }
        // Answers the writing window's title, for the command to bring it forward (composeFiles and mailto too)
        function compose(): string { return root.writer.composeNew({}) }
        // `nightmail restart` and `quit`: what is being written is saved first, as when its window is closed
        function quit(): void { root.writer.quit(true) }
        // `nightmail new FILE…`: the files' absolute paths, one a line (qs ipc takes a JSON list's brackets for its own)
        function composeFiles(paths: string): string { return root.writer.composeFiles(paths.split("\n").filter(p => p)) }
        // Settings › Apps › Mail (`nightmail settings`)
        function openSettings(): void { root.win.showSettings = true }
        // "shown" when the window was hidden (see visible), for `nightmail`: the kit's focus() wouldn't find it and
        // would start Mail again, losing the message being written.
        function reveal(): string { if (root.win.visible) return ""; root.win.visible = true; return "shown" }
        // A mailto: link (`nightmail mailto:…`, when Mail is the email app: launcher › Settings › Apps › Default apps)
        function mailto(url: string): string { return root.writer.composeNew(root.win.mailtoFields(url)) }
        // A notification's click and Reply button (lib/notify.py, through `nightmail show` and `reply`).
        // (Not "show": `qs ipc call` takes that word for its own command.)
        function openMessage(id: string): void { root.win.openMessage(id, null) }
        function replyTo(id: string): void { root.win.openMessage(id, () => root.win.compose("all")) }
        function claudeReply(id: string): void { root.win.openMessage(id, () => root.win.compose("claude")) }
        // The Claude writes card's Enter and Esc (`nightmail claude-reply`, `claude-cancel`)
        function claudeAnswer(json: string): void { const a = JSON.parse(json); root.writer.composer.answered(a.gen, a.text, a.read) }
        function claudeCancel(gen: string): void { if (parseInt(gen) === root.writer.composer.gen) root.writer.composer.bodyEdit.forceActiveFocus() }
    }
}
