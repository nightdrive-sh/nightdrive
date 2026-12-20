import QtQuick
import qs
import qs.kit

// Forge's settings (⌘, or `nightforge settings`): OctoPrint's address and its key, the library's folder, the quiet hours and
// what Claude's watch does with a print it is sure failed (#4477: pause, and an alarm too; neither: it only tells). ⏎ saves what
// was changed and asks the printer at once, so a wrong address or key is told here, with the panel still open. The key
// goes to the keyring through nightforge's stdin; it is never read back, the field only says whether there is one.
AppPanel {
    id: p
    required property var store
    required property var toast
    property var conf: ({ address: "", key: false, library: "" })
    property string problem: ""
    property bool saving: false
    visible: false
    cardWidth: Math.min(520, parent ? parent.width - 32 : 520)
    spacing: 16

    function open() {
        if (visible) return
        problem = ""
        saving = false
        key.text = ""
        fill({ address: "", key: false, library: "" })
        visible = true
        address.input.forceActiveFocus()
        store.act(["config"], d => { if (p.visible && !p.saving) { p.fill(d); address.input.selectAll() } })
    }
    function fill(d) {
        conf = d; address.text = d.address; folder.text = d.library; quiet.text = hours(d)
        pauses.on = d.guard_sure !== "tell"; alarms.on = d.guard_sure === "alarm" || !d.guard_sure
    }
    readonly property string sure: !pauses.on ? "tell" : alarms.on ? "alarm" : "pause"
    // As they are typed: "23:00-07:00", empty when there are none
    function hours(d) { return (d.quiet || []).map(t => Regional.time(t)).join(" – ") }
    function close() { visible = false; key.text = "" }

    function save() {
        if (saving || !conf.library) return                 // not read yet
        const url = address.text.trim().replace(/\/+$/, ""), where = folder.text.trim()
        const toPrinter = url !== "" && (url !== conf.address || key.text !== ""), toFolder = where !== "" && where !== conf.library
        const toQuiet = quiet.text.trim() !== hours(conf)
        const toSure = conf.guard_sure !== undefined && sure !== conf.guard_sure
        problem = ""
        // What is under way is followed by its address and its folder in the library
        if (store.printing && (toFolder || (toPrinter && url !== conf.address))) { problem = "Wait until the print is ready to change these."; return }
        if (store.waiting && (toFolder || (toPrinter && url !== conf.address))) { problem = "A print waits for its time: cancel it first to change these."; return }
        if (!toPrinter && !toFolder && !toQuiet && !toSure) { close(); return }
        saving = true
        const failed = () => { saving = false }
        const saved = s => {
            saving = false
            store.readStatus()
            const no = !s ? "" : s.state === "offline" ? "Saved, but OctoPrint doesn't answer at that address."
                     : s.state === "error" ? store.clean(s.message || "The printer has an error.").replace(/: nightforge printer .*$/, ".") : ""
            if (no) { problem = no; store.act(["config"], d => p.conf = d); return }
            close()
            toast.show(s ? "Saved: the printer answers" : "Saved")
        }
        const printer = () => toPrinter ? store.act(["printer", url], saved, failed, key.text) : saved(null)
        const library = () => toFolder ? store.act(["library", where], printer, failed) : printer()
        const quietHours = () => toQuiet ? store.act(["quiet", quiet.text.trim() || "off"], library, failed) : library()
        if (toSure) store.act(["guard", "sure", sure], quietHours, failed); else quietHours()
    }
    // The command's own words, here rather than in a toast under the panel
    Connections { target: p.store; enabled: p.saving; function onFailed(text) { p.problem = text } }
    onOutsideTapped: close()

    Text { text: "Settings"; color: p.c.title; font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
    AppField {
        id: address
        width: parent.width; c: p.c
        label: "OctoPrint's address"; hint: "http://192.168.1.20:5000"
        onAccepted: p.save(); onEscaped: p.close()
    }
    AppField {
        id: key
        width: parent.width; c: p.c
        label: "API key"; hint: p.conf.key ? "in the keyring; a new one replaces it" : "OctoPrint's Settings › Application Keys"
        input.echoMode: TextInput.Password
        onAccepted: p.save(); onEscaped: p.close()
    }
    AppField {
        id: folder
        width: parent.width; c: p.c
        label: "Library"; hint: "new prints go here, the old ones stay where they are"
        onAccepted: p.save(); onEscaped: p.close()
    }
    AppField {
        id: quiet
        width: parent.width; c: p.c
        label: "Quiet hours"; hint: "a print that would finish then is offered for after them; empty: none"
        onAccepted: p.save(); onEscaped: p.close()
    }
    // Claude's watch, where the user turned it on for a print: a fault it is sure of (came loose, spaghetti)
    AppCheck { id: pauses; c: p.c; label: "Claude's watch pauses a print it is sure has failed"; on: true; onAccepted: p.save() }
    AppCheck { id: alarms; c: p.c; visible: pauses.on; label: "…and raises an alarm"; on: true; onAccepted: p.save() }
    // The printer's or the command's answer; the next save clears it, ✕ sooner
    AppNote {
        width: parent.width
        c: p.c
        text: p.problem
        onDismissed: p.problem = ""
    }
    // The kit's answers, as Files' Print panel's (#4927): large pills with their keys as caps
    Row {
        spacing: 8
        AppButton { c: p.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: p.saving ? "Asking the printer…" : "Save"; cap: "⏎"; onClicked: p.save() }
        AppButton { c: p.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: p.close() }
    }
}
