import QtQuick
import Quickshell
import qs.kit
import "Secret.js" as Secret

// What is written and not sent, each with its conversation: there again as the user comes back to it, and over the
// window's end too, a close, a restart, a crash or a kill (#5964, the kit's AppDraft). It comes back into the field and
// no further: nothing is sent, joined or marked read by it.
// A line that looks like it gives a password stays in the window's memory only (Secret.js). A conversation that is gone
// (left, closed, its network removed) keeps its text on the disk, there again once it is opened or joined anew.
// A Scope beside the window: a reload reaches AppKeep there, not inside a window.
Scope {
    id: root
    required property var chat           // IrcChat
    required property var store          // Store
    required property var field          // Composer
    property var leave: () => quit()
    signal failed(string why)

    // id → { text, nick }; nick: the person, while a conversation with them is open. The made-up world (`chat demo`) has
    // its own, which never reach the disk: its channels have the same names as real ones
    property var real: ({})
    property var made: ({})
    readonly property var texts: chat.demo ? made : real
    property string of: ""               // whose text the field has; "" as it changes

    function put(id, what) {
        const m = Object.assign({}, texts)
        if (what) m[id] = what; else delete m[id]
        if (chat.demo) made = m; else real = m
    }
    function nickOf(id) { const c = chat.conversations.find(x => x.id === id); return c ? c.nick : "" }
    function typed(text) {
        if (!of) return
        if (text.trim()) put(of, { text: text, nick: nickOf(of) })
        else if (texts[of]) { put(of, null); draft.now() }      // sent or emptied: off the disk at once, not to come back
    }
    function show(id) {
        of = ""
        const had = texts[id]
        field.put(had ? had.text : "")
        of = id
        if (had && had.nick !== nickOf(id)) typed(had.text)     // opened again
    }
    // Left or closed by the user: its text waits, but doesn't open the conversation at the next start
    function left(id) { if (texts[id]) put(id, { text: texts[id].text, nick: "" }) }
    function quit() { draft.quit() }

    Connections { target: root.field; function onTextChanged() { root.typed(root.field.text) } }
    Connections { target: root.store; function onPickedChanged() { root.show(root.store.picked) } }

    // Someone not written to yet: soju, which tells the conversations, doesn't know of it, and the text would be out of
    // sight. Opened as a click on their name does, once the network has told its own (its nick comes last)
    function reopen() {
        if (chat.demo) return
        for (const id in real) {
            const net = id.slice(0, id.indexOf("/"))
            if (real[id].nick && chat.nickOn(net) && !nickOf(id)) chat.talkTo(real[id].nick, net)
        }
    }
    Connections { target: root.chat; function onNicksChanged() { root.reopen() } }

    // Two texts for one conversation (another window's, or typed before this one came): the same one further on, or both
    function both(kept, now) {
        if (!now || kept.startsWith(now)) return kept
        return now.startsWith(kept) ? now : kept + "\n" + now
    }

    AppDraft {
        id: draft
        name: "chat"
        value: {
            const out = {}
            for (const id in root.real)
                if (!Secret.gives(root.real[id].text, id.slice(id.indexOf("/") + 1))) out[id] = root.real[id]
            return Object.keys(out).length ? out : null
        }
        put: saved => {
            const m = Object.assign({}, root.real)
            for (const id in saved) m[id] = { text: root.both(String(saved[id].text), m[id] ? m[id].text : ""), nick: String(saved[id].nick || "") }
            root.real = m
            if (root.of && !root.chat.demo && saved[root.of]) root.show(root.of)
            root.reopen()
            return true
        }
        leave: () => root.leave()
        onFailed: why => root.failed(why)
    }
}
