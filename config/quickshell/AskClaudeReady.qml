pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// What Ask Claude still needs on this computer (#4568): Claude Code, its sign-in, or Nightdrive's tools in it
// (`ask-claude --missing`). Ask Claude shows it in its field's place (AskClaudeSetup.qml), with a button that puts it
// right; without it ⌘⌥Space (now Hyper Space) opened Claude Code in a terminal, and nothing said why.
// Looked at as the desktop starts, so the first opening is right at once, and each time Ask Claude opens, as any of it
// may change elsewhere (Settings › Claude › Access, a terminal). Nothing is turned on before the button.
Singleton {
    id: r

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts"
    property string missing: ""          // "claude", "signin", "tools", or "": nothing, or not known yet
    property bool working: false         // the tools are being turned on
    property string error: ""            // why they weren't

    function check() { if (checker.running) checker.again = true; else checker.running = true }

    // The button. True when it goes on in a terminal, which needs the keyboard: the toast closes for it
    function fix() {
        if (working) return false
        error = ""
        if (missing === "tools") { working = true; installer.running = true; return false }
        if (missing === "") return false
        Quickshell.execDetached([scripts + "/claude-setup", missing === "claude" ? "install" : "signin"])
        return true
    }

    Process {
        id: checker
        property bool again: false       // asked while running: what it looked at may have changed since
        property string said: ""         // what installing said, the error if the tools are still missing after it
        running: true
        command: [r.scripts + "/ask-claude", "--missing"]
        stdout: StdioCollector { id: found }
        onExited: code => {
            if (again) { again = false; Qt.callLater(() => checker.running = true); return }
            if (code === 0) r.missing = found.text.trim()
            if (r.working && !installer.running) {
                r.error = r.missing === "tools" ? said || "The tools didn't turn on" : ""
                r.working = false
            }
        }
    }
    // As the switch in Settings › Claude › Access (ClaudeAccessLevels.qml): the press is the user's yes, and install
    // writes Normal as the level when none has been chosen
    Sh {
        id: installer
        script: '"$HOME/.local/bin/nightdrive" mcp install --yes'
        onResult: text => checker.said = installer.exitCode === 0 ? "" : text.trim().split("\n").pop()
        onRunningChanged: if (!running) r.check()
    }
}
