import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.kit as Kit

// Claude's confirmation card: an action with consequences (sending a mail, a device, installing) that Claude asked
// Nightdrive's MCP server to do waits here for the user (config/mcp/confirm.py, Dashboard #1766), and so does any call
// whose right the user set to Ask in Access (#1831): a read, a change, a delete, each with its own heading and a line
// on what follows from allowing it. It shows the tool and every argument as plain text; Enter or Allow runs it, Esc or
// Deny refuses, and so does the countdown running out. A card longer than the screen allows only once it has been
// scrolled to the end (#1837): a mail's last lines or a package list's tail mustn't go unseen. A card that asks only
// because Claude made many changes in a row (config/mcp/pace.py) also has Allow all (⇧ Enter): the area's next
// changes then run without a card for a minute (#3224). access_request's card (config/mcp/grants.py, #5554) asks for a
// right Access has at No, and answers Once (⏎), This session (⇧⏎) or Always (⌃⏎) instead of Allow.
// confirm.py treats anything but an allow as a refusal: a card that never opened, closed or reloaded without an answer.
//   qs ipc call claudeConfirm open <file>   shows the request (confirm.py's JSON): "shown <md5 of what was read>", or
//                                           "busy" while another card is up (confirm.py tries again)
//   qs ipc call claudeConfirm answer <id>   allow | rest | session | always | deny | timeout (once, then forgotten),
//                                           pending, or gone
//   qs ipc call claudeConfirm close <id>    refuses it (confirm.py gave up)
// There is deliberately no IPC call that allows: only a key or a click on the card does. While you are away, the card
// may be on Companion's phone too (config/mcp/phone.py, #4398): an answer there makes confirm.py close this one.
// The card doesn't take the keyboard from someone typing: it shows at once but asks for no keyboard at all until the
// typing pauses (Typing.qml, the rule Claude's window tools keep) or it is clicked, and only then takes it; Enter counts
// only a moment after that, so a key already on its way doesn't answer it. Not OnDemand meanwhile: Hyprland gives an
// on-demand layer the keyboard as it appears, which cut the user's typing off (Dashboard #1987). Shown in Ask Claude's
// conversation, its Enter is the field's, so the same pause arms it there, and every key in the field disarms it again
// (disarm()): an Enter meant to send what was typed never allows it (Dashboard #1921).
// (Not named *Menu.qml: shell.qml treats those as top bar menus.)
PanelWindow {
    id: win
    readonly property int armDelay: 700         // ms after the card appears (a click) or gets the keyboard (Enter) before Allow counts

    property bool open: false
    property var req: ({})                      // { id, title, source, tool, heading?, note?, glyph, fields: [...], timeout, rest?, grant? }
    property bool grabbed: false                // the card has the keyboard
    property bool armed: false                  // a click on Allow counts now
    property bool keyArmed: false               // Enter counts now
    property int left: 0                        // seconds until the countdown refuses
    property bool scrolledToEnd: false          // a long card has been seen to its end (it stays so when scrolled back)
    // Allow counts once everything has been on screen: a short card at once, a long one once scrolled to its end.
    // Read when Allow or Enter is pressed, after armDelay, so the new card's height has been laid out by then
    readonly property bool seenAll: scrolledToEnd || flick.atEnd
    property var verdicts: ({})                 // id → allow | rest | deny | timeout, until confirm.py collects it
    // Shown in Ask Claude's conversation instead (AskClaudeConfirm.qml), when it is in view and the request is short:
    // everything on it is on screen there at once, and its keys are Enter and Esc in Ask Claude's field. A long one
    // (a mail's text) gets this card, to be read to the end; so does a short one if the conversation goes out of view
    property bool inlined: false
    // Which conversation shows it (AskClaudeSession.inlineTarget): the toast's, or a window's whose turn asked (#4502)
    property var inlineTo: null
    readonly property int inlineFields: 6
    Component.onCompleted: AskClaudeSession.card = win
    // A Quickshell reload destroys this card; a reference left behind is truthy but its properties read undefined,
    // which made AskClaudeSession.pendingCard's binding warn "Unable to assign [undefined] to bool" (#3204)
    Component.onDestruction: if (AskClaudeSession.card === win) AskClaudeSession.card = null
    Connections {
        target: win.inlineTo
        function onViewingChanged() { if (!win.inlineTo.viewing) win.uninline() }
    }
    // Out of the conversation (out of view, or moved to a window): the full card, armed afresh. The conversation's
    // pause may have keyTimer running: left to fire, it armed Enter here before the card had the keyboard (#4760)
    function uninline() {
        if (!inlined || !open) return
        inlined = false; inlineTo = null; keyArmed = false; armed = false
        keyTimer.stop()
        armTimer.restart()
    }

    function show(path) {
        if (open) return "busy"
        reqFile.path = ""; reqFile.path = path
        const text = reqFile.text()
        let r
        try { r = JSON.parse(text) } catch (e) { return "bad" }
        if (!r || typeof r.id !== "string" || !Array.isArray(r.fields)) return "bad"
        req = r
        left = Math.max(5, r.timeout || 60)
        const f = Hyprland.focusedMonitor
        screen = (f && Quickshell.screens.find(s => s.name === f.name)) || Quickshell.screens[0]
        grabbed = false; armed = false; keyArmed = false
        flick.contentY = 0
        scrolledToEnd = false
        // Not one with Allow all or a grant's answers: Ask Claude's toast has only Allow and Deny
        const to = AskClaudeSession.inlineTarget(r)
        inlined = !!to && !r.rest && !r.grant && r.fields.length <= inlineFields && r.fields.every(f => !f.long)
        inlineTo = inlined ? to : null
        open = true
        armTimer.restart()
        return "shown " + Qt.md5(text)
    }
    function decide(v) {
        if (!open) return
        verdicts[req.id] = v
        open = false; grabbed = false; armed = false; keyArmed = false; inlined = false; inlineTo = null
        armTimer.stop(); keyTimer.stop()
    }
    // A key in Ask Claude's field while the card is shown there: typing, so Enter waits for the next quiet second
    function disarm() {
        if (!open || !inlined) return
        keyArmed = false
        keyTimer.stop()
        inlineTyping.reset()
    }
    function grab() {
        if (!open || grabbed) return
        grabbed = true
        keys.forceActiveFocus()
        // Enter counts only armDelay after the keyboard came, whatever armed it before (#4760)
        keyArmed = false
        keyTimer.restart()
    }

    IpcHandler {
        target: "claudeConfirm"
        function open(path: string): string { return win.show(path) }
        function answer(id: string): string {
            if (id in win.verdicts) {
                const v = win.verdicts[id]
                delete win.verdicts[id]
                return v
            }
            return win.open && win.req.id === id ? "pending" : "gone"
        }
        function close(id: string): void { if (win.open && win.req.id === id) win.decide("deny") }
    }

    FileView { id: reqFile; blockLoading: true; printErrors: false }
    // The apps' look, for the buttons: Deny and Allow are the kit's AppButton with their keys as caps, as Tasks' own
    // Allow / Deny (ClaudePermit.qml), rather than a look of this card's own (#4917)
    Kit.AppLook { id: look }

    // Typing elsewhere keeps the keyboard there: the card takes it once the typing has paused
    Typing {
        active: win.open && !win.grabbed && !win.inlined
        onPaused: win.grab()
    }
    // In the conversation the toast keeps the keyboard, so the pause arms Enter instead. Only the pause arms: the Enter
    // that answers is a key too, and disarming on typing here could race it. The field disarms (disarm())
    Typing {
        id: inlineTyping
        active: win.open && win.inlined
        onPaused: keyTimer.restart()
    }
    Timer { id: armTimer; interval: win.armDelay; onTriggered: win.armed = true }
    Timer { id: keyTimer; interval: win.armDelay; onTriggered: win.keyArmed = true }
    Timer {
        running: win.open
        interval: 1000; repeat: true
        onTriggered: if (--win.left <= 0) win.decide("timeout")
    }

    visible: open && !inlined
    color: "transparent"
    implicitWidth: card.width
    implicitHeight: card.height
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: grabbed ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    WlrLayershell.namespace: "claude-confirm"

    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
            const page = flick.height - 40
            if (e.key === Qt.Key_Escape) win.decide("deny")
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                if (!e.isAutoRepeat && win.keyArmed && win.seenAll) {
                    const shift = e.modifiers & Qt.ShiftModifier, ctrl = e.modifiers & Qt.ControlModifier
                    if (win.req.grant) win.decide(ctrl ? "always" : shift ? "session" : "allow")
                    else win.decide(win.req.rest && shift ? "rest" : "allow")
                }
            }
            else if (e.key === Qt.Key_Down) flick.scrollBy(40)
            else if (e.key === Qt.Key_Up) flick.scrollBy(-40)
            else if (e.key === Qt.Key_PageDown || e.key === Qt.Key_Space) flick.scrollBy(page)
            else if (e.key === Qt.Key_PageUp) flick.scrollBy(-page)
            else return
            e.accepted = true
        }
    }

    Rectangle {
        id: card
        // A grant's four answers need more room than Deny and Allow
        width: Math.min(win.req.grant ? 660 : 560, (win.screen ? win.screen.width : 600) - 32)
        height: body.implicitHeight + 36
        radius: 14
        color: Theme.launcherBg
        border { color: Theme.warning; width: 1 }
        // A click anywhere on the card gives it the keyboard
        MouseArea { anchors.fill: parent; onPressed: win.grab() }

        Column {
            id: body
            x: 18; y: 18
            width: parent.width - 36
            spacing: 14

            Row {
                width: parent.width
                spacing: 10
                Text {
                    id: glyph
                    width: 36
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignHCenter
                    text: Icons.g(win.req.glyph || "shield-alert")
                    color: Theme.warning
                    font { family: Icons.familyThin; pixelSize: 30 }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - glyph.width - 10
                    spacing: 2
                    Text {
                        width: parent.width
                        // An act's title says what it does ("Send an email"); an Ask names the kind, then the tool
                        text: win.req.heading || "Claude asks to: " + (win.req.title || "")
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        color: Theme.title
                        // A dialog's question: lead and demibold, as Inter's bold read heavy beside the rows (#4917)
                        font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.demibold }
                    }
                    Text {
                        width: parent.width
                        text: (win.req.source || "") + " · " + ((win.req.heading ? win.req.title : win.req.tool) || "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: Theme.dim
                        font { family: Theme.font; pixelSize: Theme.size.small }
                    }
                }
            }

            // Every argument, scrolling when they don't fit in most of the screen
            Item {
                width: parent.width
                height: Math.min(fields.implicitHeight, (win.screen ? win.screen.height : 800) * 0.6)
                Flickable {
                    id: flick
                    anchors.fill: parent
                    contentHeight: fields.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    function scrollBy(d) { contentY = Math.max(0, Math.min(contentHeight - height, contentY + d)) }
                    readonly property bool atEnd: contentY + height >= contentHeight - 1
                    // Only a scroll the user made counts (show() puts contentY back to 0 while the old card's height
                    // may still be laid out). Not atEnd here: this handler can run before that binding is updated
                    onContentYChanged: if (contentY > 0 && contentY + height >= contentHeight - 1) win.scrolledToEnd = true
                    Column {
                        id: fields
                        width: flick.width
                        spacing: 10
                        Repeater {
                            model: win.req.fields || []
                            ClaudeConfirmField {
                                required property var modelData
                                width: fields.width
                                entry: modelData
                            }
                        }
                        Text {
                            visible: (win.req.fields || []).length === 0
                            text: "No details: the tool takes no arguments."
                            color: Theme.dim
                            font { family: Theme.font; pixelSize: Theme.size.small }
                        }
                    }
                }
                // More below: the bottom fades while there is more to scroll to
                Rectangle {
                    visible: flick.contentY + flick.height < flick.contentHeight - 1
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: 40
                    gradient: Gradient {
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: 1; color: Theme.launcherBg }
                    }
                }
            }

            // What follows from allowing it: a read goes to Anthropic, a change can be undone, a delete maybe not
            Text {
                visible: !!win.req.note
                width: parent.width
                text: win.req.note || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.small }
            }

            // A grant's three answers leave no room for the countdown beside them
            Text {
                visible: !!win.req.grant
                width: parent.width
                text: countdown.text
                color: countdown.color
                font: countdown.font
            }

            Item {
                width: parent.width
                height: allowButton.height
                Kit.AppButton {
                    id: deny
                    c: look; large: true
                    glyph: "x"; label: "Deny"; cap: "Esc"
                    onClicked: win.decide("deny")
                }
                Text {
                    id: countdown
                    visible: !win.req.grant
                    anchors { left: deny.right; leftMargin: 12; right: restButton.visible ? restButton.left : allowButton.left; rightMargin: 12
                              verticalCenter: deny.verticalCenter }
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                    // Not the keyboard yet after a moment: someone is typing elsewhere
                    text: (!win.grabbed && win.left < (win.req.timeout || 60) - 1 ? "Click or stop typing to answer · "
                           : !win.seenAll ? "Scroll to the end to allow · " : "") + "Denied in " + win.left + " s"
                    color: win.left <= 10 ? Theme.warning : Theme.dim
                    font { family: Theme.font; pixelSize: Theme.size.small }
                }
                // Not enabled: false, which would also fade them, but dimmed by hand and the click refused until armed
                Kit.AppButton {
                    id: restButton
                    visible: !!win.req.rest
                    anchors { right: allowButton.left; rightMargin: 8 }
                    c: look; large: true
                    glyph: "check-check"; label: "Allow all"; cap: "⇧⏎"
                    opacity: win.armed && win.seenAll ? 1 : 0.4
                    onClicked: if (win.armed && win.seenAll) win.decide("rest")
                }
                Kit.AppButton {
                    id: alwaysButton
                    visible: !!win.req.grant
                    anchors { right: sessionButton.left; rightMargin: 8 }
                    c: look; large: true
                    label: "Always"; cap: "⌃⏎"
                    opacity: win.armed && win.seenAll ? 1 : 0.4
                    onClicked: if (win.armed && win.seenAll) win.decide("always")
                }
                Kit.AppButton {
                    id: sessionButton
                    visible: !!win.req.grant
                    anchors { right: allowButton.left; rightMargin: 8 }
                    c: look; large: true
                    label: "This session"; cap: "⇧⏎"
                    opacity: win.armed && win.seenAll ? 1 : 0.4
                    onClicked: if (win.armed && win.seenAll) win.decide("session")
                }
                Kit.AppButton {
                    id: allowButton
                    anchors.right: parent.right
                    c: look; large: true; strong: true
                    glyph: "check"; label: win.req.grant ? "Once" : "Allow"; cap: "⏎"
                    opacity: win.armed && win.seenAll ? 1 : 0.4
                    onClicked: if (win.armed && win.seenAll) win.decide("allow")
                }
            }
        }
    }
}
