import QtQuick
import qs
import qs.kit

// Forge's settings (⌘, or `nightforge settings`): OctoPrint's address and its key, and the library's folder. ⏎ saves what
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
    function fill(d) { conf = d; address.text = d.address; folder.text = d.library }
    function close() { visible = false; key.text = "" }

    function save() {
        if (saving || !conf.library) return                 // not read yet
        const url = address.text.trim().replace(/\/+$/, ""), where = folder.text.trim()
        const toPrinter = url !== "" && (url !== conf.address || key.text !== ""), toFolder = where !== "" && where !== conf.library
        problem = ""
        // What is under way is followed by its address and its folder in the library
        if (store.printing && (toFolder || (toPrinter && url !== conf.address))) { problem = "Wait until the print is ready to change these."; return }
        if (!toPrinter && !toFolder) { close(); return }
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
        if (toFolder) store.act(["library", where], printer, failed); else printer()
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
    Text {
        visible: p.problem !== ""
        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: p.problem
        color: p.c.danger; font.family: p.c.font; font.pixelSize: Theme.size.small
    }
    Row {
        spacing: 8
        AppPanelButton { c: p.c; label: p.saving ? "Asking the printer…" : "Save"; strong: true; keys: ["Enter"]; onClicked: p.save() }
        AppPanelButton { c: p.c; label: "Cancel"; keys: ["Esc"]; onClicked: p.close() }
    }
}
