import QtQuick
import Quickshell
import qs

// Claude writes (⌘⇧C, ../ClaudeWrite.qml): the model, whether it works in terminals, your own instructions,
// sent with every request, and the apps of your own that it leaves out. hypr/scripts/claude-write reads and writes them
// all (set, instructions, add, remove, edit, block, unblock, always)
Scope {
    id: w
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/claude-write"
    readonly property var models: [["sonnet", "Sonnet", "Fast, and good for most text"], ["opus", "Opus", "The best writing, slower"],
                                   ["haiku", "Haiku", "The fastest"]]
    property string model: "sonnet"
    property bool terminals: false
    property var blocked: []                 // your own left-out apps: window classes
    property var on: []                      // the instructions in use
    property var examples: []                // the template's, still commented out
    property bool loaded: false              // the instructions are read
    property var error: null                 // why the last change failed: { of: model | terminals | instructions | apps, why }
    signal failed(string why)
    readonly property string inUse: on.length ? on.length + " in use" : "None"
    readonly property string leftOut: blocked.length ? blocked.length + (blocked.length === 1 ? " app" : " apps") : "None"

    function read() {
        settingsProc.reread(); instrProc.reread()
        if (always === null) alwaysProc.running = true
    }
    function modelName(id) { const f = models.find(m => m[0] === id); return f ? f[1] : id }
    function says(of) { return error && error.of === of ? error.why : "" }

    // Changes show at once; the script writes them one at a time and in order (a quick add then remove ends removed,
    // #4755), and all is read again after the last
    function write(of, args) { error = null; writer.write([script].concat(args), of) }
    function setModel(v) { model = v; write("model", ["set", "model", v]) }
    function setTerminals(v) { terminals = v; write("terminals", ["set", "terminals", v ? "true" : "false"]) }
    // Why a line can't be an instruction, or "": the file takes a # line as a comment, so claude-write refuses one (#4755)
    function refuses(line) {
        return line.startsWith("#") ? "An instruction can’t start with #: the file reads such a line as a comment"
             : on.indexOf(line) >= 0 ? "Already in use" : ""
    }
    function add(line) {
        on = on.concat([line]); examples = examples.filter(e => e !== line)
        write("instructions", ["add", line])
    }
    function remove(line) {
        on = on.filter(l => l !== line)
        write("instructions", ["remove", line])
    }
    function edit() { Quickshell.execDetached([script, "edit"]) }       // in the text editor
    function block(cls) { blocked = blocked.filter(b => b !== cls).concat([cls]); write("apps", ["block", cls]) }
    function unblock(cls) { blocked = blocked.filter(b => b !== cls); write("apps", ["unblock", cls]) }

    // The apps that are always left out (the script's regex) aren't offered, nor those left out already
    property var always: null
    function openApps() {
        const mine = blocked.map(b => b.toLowerCase())
        return apps.classes().filter(c => mine.indexOf(c.toLowerCase()) < 0 && !(always && always.test(c)))
            .map(c => apps.appOf(c)).sort((a, b) => a.name.localeCompare(b.name))
    }
    function appOf(cls) { return apps.appOf(cls) }
    OpenApps { id: apps }

    function json(text) { try { return JSON.parse(text) || {} } catch (e) { return {} } }
    Sh {
        id: settingsProc
        script: 'cat "$HOME/.local/state/nightdrive/claude-write.json" 2>/dev/null'
        onResult: text => {
            if (writer.busy) return          // between two changes: the read after the last one says it
            const v = w.json(text)
            w.model = v.model || "sonnet"
            w.terminals = v.terminals === true
            w.blocked = v.blocked || []
        }
    }
    Sh {
        id: instrProc
        command: [w.script, "instructions"]
        onResult: text => {
            if (writer.busy) return
            const v = w.json(text)
            w.on = v.on || []; w.examples = v.examples || []; w.loaded = true
        }
    }
    Sh {
        id: alwaysProc
        command: [w.script, "always"]
        onResult: text => { try { w.always = new RegExp(text.trim(), "i") } catch (e) { w.always = null } }
    }
    Writes {
        id: writer
        name: "claude-write"
        onWritten: (of, text, code) => {
            if (code !== 0) { w.error = { of: of, why: text.trim() || "claude-write failed" }; w.failed(w.error.why) }
            if (!busy) { instrProc.reread(); settingsProc.reread() }
        }
    }
}
