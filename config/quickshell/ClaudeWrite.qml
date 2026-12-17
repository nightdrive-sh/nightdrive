import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.kit as Kit

// Claude writes: the preview after ⌘⇧C, in the middle of the window (hypr/scripts/claude-write, which reads the
// selection and the window; the place: ClaudeWritePlace.qml). Claude's text shows here first, and goes in place of the
// selection only with Enter: Esc or a click outside cancels, ⌘⇧C again writes another version; the card's buttons do
// the same with the mouse (the kit's AppButton, its key as a cap, as ClaudeConfirm.qml's, #4974).
// In a terminal it is the command for what the selection asked, with a warning when it deletes, overwrites or needs
// root; Enter puts it on the command line, it doesn't run it. In a Claude Code session (meta.claude) it is text, and
// Enter inserts it at the prompt's cursor: a terminal can't replace a selection.
// With nothing selected just now (an empty document) the card asks what to write instead, and Enter inserts it at the
// cursor: a selection stays on offer long after it's gone from the screen, so only one made in the last minute, in
// the window the key was pressed in, counts (PrimaryWatch.qml; the text itself isn't kept).
//   qs ipc call write open <dir>   (dir: the script's selection and meta.json)
//   qs ipc call write again
//   qs ipc call write close         as Esc (for testing: the card takes the keyboard)
//   qs ipc call write ask <dir>    another app's request (Mail's reply, plugins/mail): dir/meta.json { window (its
//                                  { x, y, w, h } on the desktop: the card goes in its middle), sent (the line saying
//                                  what goes to Claude), accept (Enter's hint), draft, reply, cancel (commands, as lists) }. draft prints {text, sent} or
//                                  {error}; Enter writes dir/result and runs reply instead of pasting; cancel, if given,
//                                  runs on Esc or a click outside
// (Not named *Menu.qml: shell.qml treats those as top bar menus.)
PanelWindow {
    id: win
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/claude-write"
    readonly property int maxChars: 8000   // a longer selection is sent only after an Enter: it may be more than meant

    property bool open: false
    property string dir: ""
    property var meta: ({})                // { addr, class, title, terminal, claude, x, y, chars }
    property string selection: ""
    property string sent: ""               // what goes to Claude, in a line: the selection, or an app's own words
    property string phase: ""              // ask | confirm | working | done | error
    property bool typed: false             // nothing was selected just now: what to write is asked, and inserted
    // A selection made in the last minute, in the key's window (PrimaryWatch.qml): binding to it starts its watch with
    // the shell
    readonly property real primaryAt: PrimaryWatch.at
    property string result: ""
    property string warning: ""
    property string error: ""
    property int gen: 0                    // a draft that was cancelled or replaced answers into nothing

    function show(d) {
        dir = d
        metaFile.path = ""; metaFile.path = d + "/meta.json"
        selFile.path = ""; selFile.path = d + "/selection"
        try { meta = JSON.parse(metaFile.text()) } catch (e) { return }
        const fresh = selFile.text().trim() !== "" && PrimaryWatch.fresh(meta.addr)
        typed = !meta.draft && !fresh
        selection = meta.draft || typed ? "" : selFile.text()
        sent = meta.draft ? meta.sent || "" : selection
        // The screen the window is on (its middle), else the focused one
        const w = meta.window && meta.window.w ? meta.window : null
        const px = w ? w.x + w.w / 2 : -1, py = w ? w.y + w.h / 2 : -1
        const f = Hyprland.focusedMonitor
        screen = Quickshell.screens.find(s => px >= s.x && px < s.x + s.width && py >= s.y && py < s.y + s.height)
              || (f && Quickshell.screens.find(s => s.name === f.name)) || Quickshell.screens[0]
        result = ""; warning = ""; error = ""
        open = true
        keys.forceActiveFocus()
        if (typed) { request.text = ""; phase = "ask"; request.forceActiveFocus() }
        else if (meta.chars > maxChars) phase = "confirm"
        else write()
    }
    function write() {
        gen++
        phase = "working"
        keys.forceActiveFocus()
        draft.running = false
        draft.myGen = gen
        // What was typed goes to the script's folder (only you can read it) as the request, in place of the old selection
        draft.command = meta.draft
            || (typed ? ["sh", "-c", 'umask 077; printf "%s" "$1" > "$2/request" && rm -f "$2/selection" && exec "$3" draft "$2"',
                         "_", sent, dir, script]
                      : [script, "draft", dir])
        draft.running = true
    }
    function cancel() {
        if (open && meta.cancel) Quickshell.execDetached(meta.cancel)
        gen++; draft.running = false; open = false
    }
    function accept() {
        if (phase === "confirm") { write(); return }
        if (phase === "ask") {
            if (request.text.trim() === "") return
            sent = request.text.trim(); write(); return
        }
        if (phase !== "done" || result === "") return
        open = false
        // The text to the script's folder (only you can read it), then the script puts it in place, or the app that
        // asked takes it from there
        const then = meta.reply || [script, "replace", dir]
        Quickshell.execDetached(["sh", "-c", 'umask 077; printf "%s" "$1" > "$2/result" && shift 2 && exec "$@"',
                                 "_", result, dir].concat(then))
    }

    // Hyprland's addresses with or without 0x
    function addr(a) { return String(a || "").replace(/^0x/, "") }

    // Another workspace, or the drawer (a special workspace) opening or closing, takes you away from the window the
    // text was for: the card closes as with Esc, instead of staying over a place it no longer belongs to
    Connections {
        target: Hyprland
        function onRawEvent(e) {
            if (win.open && (e.name === "workspacev2" || e.name === "activespecial")) win.cancel()
        }
    }

    FileView { id: metaFile; blockLoading: true; printErrors: false }
    FileView { id: selFile; blockLoading: true; printErrors: false }
    Sh {
        id: draft
        property int myGen: 0
        onResult: text => {
            if (myGen !== win.gen || !win.open) return
            let r = {}
            try { r = JSON.parse(text) } catch (e) { r = { error: "Claude's answer didn't come through" } }
            if (r.error) { win.error = r.error; win.phase = "error"; return }
            win.result = r.text || ""; win.warning = r.warning || ""; win.phase = "done"
            if (r.sent) win.sent = r.sent
        }
    }

    IpcHandler {
        target: "write"
        function open(dir: string): void { win.show(dir) }
        function again(): void {
            if (win.open && win.phase === "ask") win.accept()
            else if (win.open && win.phase !== "confirm") win.write()
        }
        function ask(dir: string): void { win.show(dir) }
        function close(): void { win.cancel() }
    }

    visible: open
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    WlrLayershell.namespace: "claude-write"

    MouseArea { anchors.fill: parent; onClicked: win.cancel() }

    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Escape) win.cancel()
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) win.accept()
            else return
            e.accepted = true
        }
    }

    // The card's buttons: Esc's on the left, the rest on the right with Enter's last (strong). act: what a click does,
    // the same as the key, which shows as its cap
    readonly property var buttons: phase === "done" ? [{ cap: "Esc", glyph: "x", text: "Cancel", act: "cancel" },
                                                       { cap: "⌘⇧C", glyph: "refresh-cw", text: "Write new", act: "write" },
                                                       { cap: "⏎", glyph: "check", text: meta.accept || (meta.terminal ? "Put on command line" : typed || meta.claude ? "Insert" : "Replace selection"),
                                                         act: "accept", strong: true }]
        : phase === "confirm" || phase === "ask" ? [{ cap: "Esc", glyph: "x", text: "Cancel", act: "cancel" },
                                                    { cap: "⏎", glyph: "send", text: "Send", act: "accept", strong: true }]
        : phase === "error" ? [{ cap: "Esc", glyph: "x", text: "Close", act: "cancel" },
                               { cap: "⌘⇧C", glyph: "refresh-cw", text: "Try again", act: "write" }]
        : [{ cap: "Esc", glyph: "x", text: "Cancel", act: "cancel" }]
    function act(a) {
        if (a === "cancel") cancel()
        else if (a === "accept") accept()
        else if (a === "write") write()
    }

    // The apps' look, for the buttons and the request's field: the kit's parts rather than a look of the card's own
    Kit.AppLook { id: look }

    // In the middle of the window (meta.window: the script's, or the app's that asked)
    readonly property real sx: screen ? screen.x : 0
    readonly property real sy: screen ? screen.y : 0
    ClaudeWritePlace {
        id: place
        readonly property var w: win.meta.window
        window: w && w.w ? Qt.rect(w.x - win.sx, w.y - win.sy, w.w, w.h) : Qt.rect(0, 0, 0, 0)
        screenWidth: win.width; screenHeight: win.height
        width: card.width; height: card.height
    }
    // The card around the text box: its padding, header, warning and buttons. The text box gets the rest of the room
    // below the card's top, and scrolls what doesn't fit
    readonly property real chrome: 36 + header.height + 12 + 12 + 36 + (warn.visible ? warn.height + 12 : 0)
    readonly property real textMax: Math.max(60, place.room - chrome - 28)

    Rectangle {
        id: card
        width: Math.min(520, win.width - 32)
        height: body.implicitHeight + 36
        x: place.x
        y: place.y
        radius: 14
        color: Theme.launcherBg
        border { color: Theme.primary; width: 1 }
        MouseArea { anchors.fill: parent }

        Column {
            id: body
            x: 18; y: 18
            width: parent.width - 36
            spacing: 12

            // The title, and under it what was sent in quotes, so it's clear what left the machine; the glyph is as
            // tall as the two lines
            Row {
                id: header
                width: parent.width
                spacing: 10
                Text {
                    id: glyph
                    width: 36
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignHCenter
                    text: Icons.g(win.meta.terminal ? "terminal" : "sparkles")
                    color: Theme.accent
                    font { family: Icons.familyThin; pixelSize: 30 }   // the thin stroke: at this size the regular one is heavy
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - glyph.width - 10
                    spacing: 2
                    Text {
                        text: win.meta.terminal ? "Claude writes the command" : "Claude writes"
                        color: Theme.title
                        // A dialog's title: lead and demibold, as ClaudeConfirm's (Inter's bold reads heavy)
                        font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.demibold }
                    }
                    Text {
                        visible: win.phase === "ask"
                        width: parent.width
                        text: win.meta.terminal ? "Nothing is selected, tell Claude what the command should do"
                                                : "Nothing is selected, tell Claude what to write"
                        color: Theme.dim
                        elide: Text.ElideRight
                        font { family: Theme.font; pixelSize: Theme.size.caption }
                    }
                    // The closing quote in a Text of its own, so a long line keeps it after the "…"
                    Row {
                        visible: win.phase !== "ask"
                        width: parent.width
                        Text {
                            width: Math.min(implicitWidth, parent.width - closeQuote.width)
                            text: "“" + win.sent.replace(/\s+/g, " ").trim()
                            color: Theme.dim
                            elide: Text.ElideRight
                            font { family: Theme.font; pixelSize: Theme.size.caption }
                        }
                        Text {
                            id: closeQuote
                            text: "”"
                            color: Theme.dim
                            font { family: Theme.font; pixelSize: Theme.size.caption }
                        }
                    }
                }
            }

            // Where the text comes: there from the start, with the dots in its middle while Claude writes, and the
            // question or the error in it when there is one. Asking, it is the kit's field (AppTextArea's frame): a line
            // round it, the theme colour while it has the keys
            Rectangle {
                width: parent.width
                height: win.phase === "done" ? Math.min(resultText.implicitHeight, 320, win.textMax) + 28
                      : win.phase === "ask" ? Math.min(request.implicitHeight, 160, win.textMax) + 28
                      : win.phase === "working" ? 52 : note.implicitHeight + 28
                radius: win.phase === "ask" ? 7 : 10
                // Claude's text straight on the card, the request in a frame
                color: win.phase === "done" || win.phase === "ask" ? "transparent" : Theme.card
                border { width: win.phase === "ask" ? 1 : 0; color: request.activeFocus ? look.primary : look.line }
                BusyDots {
                    anchors.centerIn: parent
                    visible: win.phase === "working"
                }
                // What to write, when nothing was selected: Enter sends, Shift+Enter starts a new line
                TextEdit {
                    id: request
                    visible: win.phase === "ask"
                    x: 16; y: 14
                    width: parent.width - 32; height: parent.height - 28
                    wrapMode: TextEdit.Wrap
                    clip: true
                    color: Qt.lighter(Theme.text, 1.12)
                    selectionColor: look.textSel; selectedTextColor: look.textSelText
                    font { family: win.meta.terminal ? "monospace" : Theme.font; pixelSize: Theme.size.body }
                    Text {
                        visible: !request.text
                        text: win.meta.terminal ? "What should the command do?" : "What should Claude write?"
                        color: Theme.dim
                        font: request.font
                    }
                    Keys.onPressed: e => {
                        if (Kit.TextKeys.key(e, request)) return
                        if (e.key === Qt.Key_Escape) win.cancel()
                        else if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) win.accept()
                        else return
                        e.accepted = true
                    }
                }
                Text {
                    id: note
                    visible: win.phase === "confirm" || win.phase === "error"
                    x: 16; y: 14
                    width: parent.width - 32
                    wrapMode: Text.Wrap
                    text: win.phase === "error" ? win.error
                        : (win.meta.chars || 0).toLocaleString() + " characters are selected. Enter sends them to Claude."
                    color: win.phase === "error" ? Theme.danger : Theme.warning
                    font { family: Theme.font; pixelSize: Theme.size.body }
                }
                Flickable {
                    id: flick
                    visible: win.phase === "done"
                    x: 16; y: 14
                    width: parent.width - 32; height: parent.height - 28
                    contentHeight: resultText.implicitHeight
                    clip: true
                    Text {
                        id: resultText
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: win.result
                        textFormat: Text.PlainText
                        color: Qt.lighter(Theme.text, 1.12)
                        lineHeight: 1.15
                        font { family: win.meta.terminal ? "monospace" : Theme.font; pixelSize: Theme.size.body }
                    }
                }
                // A longer text fades out at the bottom while there is more of it to scroll to
                Rectangle {
                    visible: flick.visible && flick.contentY + flick.height < flick.contentHeight - 1
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 }
                    height: 36; radius: 10
                    gradient: Gradient {
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 1; color: win.phase === "done" ? Theme.launcherBg : Theme.card }
                    }
                }
            }
            Row {
                id: warn
                visible: win.phase === "done" && win.warning !== ""
                width: parent.width
                spacing: 8
                Text {
                    text: Icons.g("triangle-alert")
                    color: Theme.danger
                    font { family: Icons.family; pixelSize: 14 }
                }
                Text {
                    width: parent.width - 22
                    wrapMode: Text.Wrap
                    text: win.warning
                    color: Theme.danger
                    font { family: Theme.font; pixelSize: Theme.size.body }
                }
            }

            // Three buttons with their caps don't fit the card: then all but Enter's show their glyph and cap only, the
            // label in the tip. Measured by fullWidth, which compact doesn't change, so it doesn't loop back
            Item {
                id: buttonBar
                width: parent.width
                height: 36
                readonly property bool tight: {
                    let w = first.fullWidth + 12
                    for (const k of rightButtons.children) if (k.fullWidth !== undefined) w += k.fullWidth + 8
                    return w > width
                }
                Kit.AppButton {
                    id: first
                    readonly property var b: win.buttons[0]
                    anchors.bottom: parent.bottom
                    c: look; large: true; compact: buttonBar.tight
                    tip: b.text; tipAlign: "left"
                    glyph: b.glyph; label: b.text; cap: b.cap
                    onClicked: win.act(b.act)
                }
                Row {
                    id: rightButtons
                    anchors { right: parent.right; bottom: parent.bottom }
                    spacing: 8
                    Repeater {
                        model: win.buttons.slice(1)
                        Kit.AppButton {
                            required property var modelData
                            c: look; large: true; strong: modelData.strong === true
                            compact: buttonBar.tight && !strong; tip: modelData.text
                            glyph: modelData.glyph; label: modelData.text; cap: modelData.cap
                            onClicked: win.act(modelData.act)
                        }
                    }
                }
            }
        }
    }
}
