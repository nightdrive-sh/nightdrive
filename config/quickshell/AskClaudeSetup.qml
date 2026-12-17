import QtQuick
import qs.kit as Kit

// What Ask Claude shows in its field's place while something it needs is missing (AskClaudeReady, #4568): what, what
// turning it on means, and the button. Enter is the button, Esc leaves.
// Enter counts only after a moment without keys, as on Claude's card (ClaudeConfirm.qml): someone who opens Ask Claude
// and writes at once, as they're used to, must not turn the tools on with the Enter that was to send it.
FocusScope {
    id: v
    required property QtObject look      // the kit's AppLook, for its buttons
    signal leaving()

    // --- Tunables ---
    readonly property int armDelay: 700  // ms after it shows, or after another key, before Enter or a click counts
    readonly property int recheck: 3000  // ms between looks while it shows: it may be put right elsewhere

    readonly property var texts: ({
        tools: { glyph: "sparkles", title: "Nightdrive's tools aren't on in Claude Code",
                 body: "Ask Claude needs them to use your desktop: find a mail, add a task, play an album. Once on, every "
                     + "Claude Code session has them.",
                 note: "Experimental: what Claude reads with them (mail, notes, files, a window's picture) goes to Anthropic "
                     + "in the conversation. Settings › Claude › Access limits them, at Normal unless you chose another "
                     + "level, and turns them off.",
                 button: "Turn on" },
        signin: { glyph: "log-in", title: "Claude Code isn't signed in",
                  body: "Ask Claude uses its sign-in. It opens in a terminal; then open Ask Claude again.",
                  note: "", button: "Sign in" },
        claude: { glyph: "download", title: "Claude Code isn't installed",
                  body: "Ask Claude runs on it. A terminal downloads it from Anthropic and signs you in; then open Ask "
                      + "Claude again.",
                  note: "", button: "Install" }
    })
    // The last one stays as it hides, so nothing empties under the eye
    property string what: "tools"
    readonly property string missing: AskClaudeReady.missing
    onMissingChanged: if (missing in texts) { what = missing; disarm() }
    Component.onCompleted: if (missing in texts) what = missing
    readonly property var t: texts[what]

    property bool armed: false
    function disarm() { armed = false; arm.restart() }
    Timer { id: arm; interval: v.armDelay; onTriggered: v.armed = true }
    onVisibleChanged: if (visible) disarm()
    Timer { interval: v.recheck; repeat: true; running: v.visible && !AskClaudeReady.working; onTriggered: AskClaudeReady.check() }

    function go() { if (armed && AskClaudeReady.fix()) leaving() }

    focus: true
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape) leaving()
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
            if (armed && !e.isAutoRepeat) go(); else disarm()
        } else { disarm(); return }      // a window's own keys (⌃?) still reach it
        e.accepted = true
    }

    implicitHeight: body.implicitHeight

    component Words: Text {
        width: body.width
        visible: text !== ""
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: Theme.text
        font { family: Theme.font; pixelSize: Theme.size.text }
    }
    Column {
        id: body
        width: parent.width
        spacing: 10

        Row {
            width: parent.width
            spacing: 10
            Text {
                id: glyph
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g(v.t.glyph)
                color: Theme.primary
                font { family: Icons.family; pixelSize: 18 }
            }
            Words {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - glyph.width - parent.spacing
                text: v.t.title
                color: Theme.title
                font.weight: Theme.weight.medium
            }
        }
        Words { text: v.t.body }
        Words { text: v.t.note; color: Theme.dim; font.pixelSize: Theme.size.small }
        Words { text: AskClaudeReady.error; color: Theme.warning; font.pixelSize: Theme.size.small }
        Row {
            topPadding: 4
            spacing: 8
            Kit.AppButton {
                c: v.look
                large: true; strong: true
                label: AskClaudeReady.working ? "Turning on…" : v.t.button
                cap: AskClaudeReady.working ? "" : "⏎"
                opacity: AskClaudeReady.working ? 0.6 : 1
                onClicked: v.go()
            }
            Kit.AppButton {
                c: v.look
                large: true; quiet: true
                label: "Not now"
                cap: "Esc"
                onClicked: v.leaving()
            }
        }
    }
}
