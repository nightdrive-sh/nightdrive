import Quickshell
import qs

// Files as the apps' Open and Save window, or GTK's (plugins/files, `files picker`). Never a restart of the desktop's
// portal from here, as that cuts screen sharing: where it is needed the choice counts from the next login, and `note`
// says so
Scope {
    id: p
    property var state: null                // files picker status --json; null: not read, or no Files
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.local/bin/files"
    readonly property bool there: state !== null && state.files === true
    readonly property bool on: there && state.picker === "on"
    readonly property string note: !on ? "GTK’s window opens instead"
        : state.waits ? "From the next login"
        : state.failed ? "Didn’t work on this computer, so GTK’s opens. In a terminal, files picker on tries again" : ""

    function set(on) {
        state = Object.assign({}, state, { picker: on ? "on" : "off" })
        writer.write(on ? [script, "picker", "on", "--no-restart"] : [script, "picker", "off"])
    }
    function read() { reader.reread() }
    Sh {
        id: reader
        command: [p.script, "picker", "status", "--json"]
        onResult: text => {
            if (writer.busy) return
            try { p.state = JSON.parse(text) } catch (e) { p.state = null }
        }
    }
    Writes {
        id: writer
        name: "files-picker"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "files picker failed")
            if (!busy) p.read()
        }
    }
}
