import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "AppTestProbe.js" as Probe
import "KeyTokens.js" as Tokens

// What a test sees of an app's window, and its keys (#5667): AppTestKeys loads it under testwin only, so QtTest and the
// socket are never in the user's own window. A socket and not an IpcHandler: a test presses hundreds of keys, and each
// `qs ipc` is a program of its own to start. An app's own IPC tells what its author thought of, each in
// words of its own; this reads the kit's parts and what shows, the same in every app, so one test holds them all to the
// shared keys (SharedKeys.js, kit/appkeys.py).
Item {
    id: probe
    // The window's content, whose items are read; only a window that shows answers for the program
    readonly property Item whole: Window.contentItem

    TestEvent { id: events }

    // "ctrl+shift+s", "meta+j", "G", "?", "Tab": as testwin keys has them, a capital being its Shift
    readonly property var named: ({ Return: Qt.Key_Return, Escape: Qt.Key_Escape, Tab: Qt.Key_Tab, Backtab: Qt.Key_Backtab,
        Up: Qt.Key_Up, Down: Qt.Key_Down, Left: Qt.Key_Left, Right: Qt.Key_Right, Home: Qt.Key_Home, End: Qt.Key_End,
        Delete: Qt.Key_Delete, BackSpace: Qt.Key_Backspace, F1: Qt.Key_F1, F2: Qt.Key_F2, F10: Qt.Key_F10, Menu: Qt.Key_Menu, Space: Qt.Key_Space,
        Next: Qt.Key_PageDown, Prior: Qt.Key_PageUp, Insert: Qt.Key_Insert })
    function press(chord) {
        const parts = chord === "+" ? ["+"] : chord.split("+"), name = parts.pop()
        let mods = Qt.NoModifier
        for (const m of parts) mods |= { ctrl: Qt.ControlModifier, meta: Qt.MetaModifier, shift: Qt.ShiftModifier, alt: Qt.AltModifier }[m]
        let key = named[name]
        // A plain character comes with its text, as typed: ⇧G is "G" (keyClick gives it as "g")
        if (key === undefined && !(mods & ~Qt.ShiftModifier)) {
            const c = mods & Qt.ShiftModifier ? name.toUpperCase() : name
            events.keyClickChar(c, /^[A-Z]$/.test(c) ? Qt.ShiftModifier : mods, -1)
            return
        }
        if (key === undefined) {
            key = name.toUpperCase().charCodeAt(0)      // Qt.Key_A … Z, 0 … 9 and ASCII's signs are their characters
        }
        if (key === Qt.Key_Tab && (mods & Qt.ShiftModifier)) key = Qt.Key_Backtab
        events.keyClick(key, mods, -1)
    }

    // Keys typed in a go: the window's events run between them, and on a slow machine gg's wait ran out there (#6018)
    property int goes: 0
    function type(keys) {
        Tokens.together = ++goes
        try { for (const k of keys) press(k) } finally { Tokens.together = 0 }
    }

    function typeOf(o) { return String(o).replace(/(_QMLTYPE_\d+|_QML_\d+)?\([^]*$/, "").replace(/^QQuick/, "") }
    function has(o, ...names) { return names.every(n => o[n] !== undefined) }

    // Every item that shows, in the tree's order: fn(item), depth first
    function each(o, fn) {
        // The kit's notice fades with its last words in it once it is gone (AppToast's held)
        if (!o.visible || o === probe || o.heldActions !== undefined && !o.shown) return
        fn(o)
        // A list's rows from the top down: it makes them anew as it scrolls or its model changes, and the same window came
        // to have them in another order
        const list = o.parent && has(o.parent, "currentIndex", "count", "contentY")
        const kids = list ? Array.from(o.children).sort((a, b) => a.y - b.y || a.x - b.x) : o.children
        for (let i = 0; i < kids.length; i++) each(kids[i], fn)
    }
    function words(o) {
        const out = []
        each(o, i => { if (i !== o && i.text !== undefined && i.font !== undefined && String(i.text).trim()
                           && !/[\ue000-\uf8ff]/.test(i.text)) out.push(String(i.text)) })
        return out.join(" | ").slice(0, 160)
    }

    function state() {
        const focus = [], out = { focus: focus, field: false, sheet: false, panels: [], nav: [], rows: [], lists: [], texts: [], toast: "" }
        const at = Window.activeFocusItem
        for (let p = at; p; p = p.parent) focus.push(typeOf(p))
        // A field that takes letters: a TextInput or TextEdit that can be written in
        out.field = !!at && has(at, "cursorPosition", "readOnly") && !at.readOnly
        out.typed = out.field ? String(at.text) : ""
        each(whole, i => {
            const type = typeOf(i)
            if (type === "KeySheet") out.sheet = true
            if (type === "AppToast") out.toast = String(i.text)
            // A menu closed again (AppMenu) keeps its rows and still counts as visible: shown says whether it is open
            if (has(i, "behind", "outsideTapped") || has(i, "wentBack", "asidePicked") && i.shown) out.panels.push(type)
            if (has(i, "glyphItem", "dropTarget", "selected")) out.nav.push({ label: i.label, selected: i.selected, active: i.active })
            else if (has(i, "cursorOnly", "checked", "marked")) out.rows.push({ text: words(i), selected: i.selected, marked: i.marked, checked: i.checked, active: i.active })
            else if (has(i, "currentIndex", "count", "contentY")) out.lists.push({ type: type, current: i.currentIndex, count: i.count })
            if (i.text !== undefined && i.font !== undefined && String(i.text).trim()) out.texts.push(String(i.text).slice(0, 80))
        })
        return out
    }

    // A request a line, {"keys": ["g", "g"], "quiet": 60, "width": 560}: the window that wide, the keys, then the window's state once it has held still for
    // quiet ms (a program's answer may change it after the key), or as it is after 3 s and a few looks (a busy machine takes
    // seconds for one, and two that differ are no sign that it never holds still). "since": from the state answered last,
    // with nothing done in between: still then once quiet ms have gone, with no first look to wait for as well.
    // "soon": the first look at most 60 ms after the keys, and the next quiet ms after it: a long quiet once and not twice.
    // {"call": [TARGET, FUNCTION, ARGUMENT…]}: a window's own IpcHandler, and {"said": what it returned}
    property var out: null
    property string was: ""
    property double until: 0
    property int looks: 0
    property int quiet: 60
    function ask(line, socket) {
        const q = JSON.parse(line)
        out = socket
        if (q.call) return answer(JSON.stringify(call(...q.call)))
        // A notice goes by itself, after 4 to 8 s, and no key takes it away
        if (q.hush) each(whole, i => { if (typeOf(i) === "AppToast") i.hide() })
        if (q.width) Window.window.width = q.width
        type(q.keys)
        if (!q.since) was = ""
        until = Date.now() + 3000
        looks = 0
        quiet = q.quiet || 60
        still.interval = q.soon ? Math.min(60, quiet) : quiet
        still.restart()
    }
    Timer {
        id: still
        repeat: true
        onTriggered: {
            const now = JSON.stringify(probe.state())
            interval = probe.quiet
            if (now !== probe.was && (++probe.looks < 5 || Date.now() < probe.until)) { probe.was = now; return }
            stop()
            probe.answer(now)
        }
    }
    function answer(text) { if (out) { out.write(text + "\n"); out.flush() } }

    // `qs ipc` is a program to start for each call, and an app's own keys' test makes two or three a key: more of the
    // machine's time than its window took (#6310)
    function call(target, name, ...args) {
        const h = handler(whole, target, name)
        if (!h) return { missing: true }
        try {
            const said = h[name](...args)
            return { said: said === undefined ? "" : String(said) }
        } catch (e) { return { failed: String(e) } }            // unanswered, the test would wait for its ceiling
    }
    property var handlers: ({})
    function handler(o, target, name) {
        if (o === whole && handlers[target] && typeof handlers[target][name] === "function") return handlers[target]
        if (o.target === target && typeof o[name] === "function") return handlers[target] = o
        for (const list of [o.resources, o.children]) {
            let n = 0
            try { n = list ? list.length : 0 } catch (e) { continue }       // as in AppTestKeys' widen
            for (let i = 0; i < n; i++) { const h = handler(list[i], target, name); if (h) return h }
        }
        return null
    }
    SocketServer {
        id: server
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/nightdrive/testwin/keys.sock"
        handler: Socket {
            id: socket
            parser: SplitParser { onRead: line => probe.ask(line, socket) }
        }
    }
    // The first window that shows: another may wait hidden (Mail's writing window), with nothing to read
    readonly property bool shows: Window.window !== null && Window.window.visible
    onShowsChanged: if (shows && !Probe.owner) { Probe.owner = probe; server.active = true }
    Component.onDestruction: if (Probe.owner === probe) Probe.owner = null
}
