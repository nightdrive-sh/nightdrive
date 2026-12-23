import Quickshell
import qs

// Crash reports to Claude (hypr/scripts/crash-report)
Scope {
    id: p
    property string reports: ""            // on | off, "" = not read yet
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/crash-report"
    function read() { reader.read() }
    function set(on) { reader.changed(); reports = on ? "on" : "off"; Quickshell.execDetached([script, reports]) }
    Reading { id: reader; command: [p.script, "status"]; onFound: text => p.reports = text.trim() }
}
