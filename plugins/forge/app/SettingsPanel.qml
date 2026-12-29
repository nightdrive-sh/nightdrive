import QtQuick
import qs
import qs.kit

// Forge's settings (⌘, or `nightforge settings`), one page of the kit's AppSettings: the printer, where the prints go and when they may
// finish, and what Claude's watch does with a print it is sure failed (#4477). The address and its key work only together, so they are
// drafts until Save, which asks the printer at once: a wrong one is told on the row, with the panel still open. The rest is saved as it is
// changed. The key goes to the keyring through nightforge's stdin; it is never read back, the row only says whether there is one.
AppSettings {
    id: p
    required property var store
    readonly property var none: ({ address: "", key: false, library: "", quiet: null, guard_sure: "" })
    property var conf: none
    readonly property bool read: conf.library !== ""
    property var problems: ({})             // what went wrong, by its row: printer, folder, quiet, sure
    property bool asking: false             // the printer, for a new address or key
    property var answered: null             // what it said to that (nightforge status), until the window's own reading brings another
    readonly property var printer: answered || store.printer
    // What is under way is followed by its address and its folder in the library
    readonly property bool locked: store.printing || !!store.waiting
    readonly property string lockedNote: store.printing ? "You can change this when the print is ready." : "A print is waiting to start. Cancel it to change this."
    readonly property string typed: address.text.trim().replace(/\/+$/, "")
    readonly property bool changed: typed !== "" && (typed !== conf.address || key.text !== "")
    visible: false
    onCloseAsked: close()

    function open() {
        if (visible) return
        problems = ({})
        conf = none
        forget()
        visible = true
        store.act(["config"], d => {
            if (!p.visible) return
            p.conf = d
            p.forget()
            // Nothing is set up yet: straight to where that begins
            if (!d.address) address.input.forceActiveFocus()
        })
    }
    function close() { visible = false; forget() }
    // The fields as the settings are, whatever was typed
    function forget() { address.text = conf.address; key.text = ""; folder.text = conf.library; quiet.text = hours }
    // As they are typed: "23:00 – 07:00", empty when there are none
    readonly property string hours: (conf.quiet || []).map(t => Regional.time(t)).join(" – ")

    // An error is about what was typed: any change to the field takes it away
    function problem(row, text) { if ((problems[row] || "") !== text) problems = Object.assign({}, problems, { [row]: text }) }
    function change(row, args, then, input) {
        problem(row, "")
        // Its failure is told on the row, or in the window's toast once the panel is closed
        store.act(args, then, text => { if (row === "printer") asking = false; problem(row, text) }, input, () => p.visible)
    }
    function keep(part) { conf = Object.assign({}, conf, part) }
    Connections { target: p.store; function onPrinterChanged() { p.answered = null } }

    function savePrinter() {
        if (asking || !read || !changed) return
        if (locked && typed !== conf.address) return
        asking = true
        const url = typed, secret = key.text
        change("printer", ["printer", url], s => {
            asking = false
            if (key.text === secret) key.text = ""
            answered = s
            store.readStatus()
            // The address as nightforge wrote it, the keys still in its field or not (a click on Save leaves them there)
            store.act(["config"], d => { p.conf = d; if (typed === url) address.text = d.address })
        }, secret)
    }
    // What is wrong with the printer, "" when nothing is
    readonly property string fault: printer.state === "offline" ? "OctoPrint doesn't answer at this address."
        : printer.state === "error" ? store.clean(printer.message || "The printer has an error.").replace(/: nightforge printer .*$/, ".") : ""
    function saveFolder(text) {
        const to = text.trim()
        if (!read || locked || to === conf.library) { folder.text = conf.library; return }
        change("folder", ["library", "--", to], d => { keep({ library: d.library }); if (!folder.input.activeFocus) folder.text = d.library })
    }
    function saveQuiet(text) {
        if (!read) return
        change("quiet", ["quiet", "--", text.trim() || "off"], d => { keep({ quiet: d.quiet }); if (!quiet.input.activeFocus) quiet.text = hours })
    }
    // A print began meanwhile: what can't be changed now is as it was, and the keys don't stay in a field that is off
    onLockedChanged: {
        if (!visible || !locked) return
        if (typed !== conf.address) { address.text = conf.address; key.text = "" }
        folder.text = conf.library
        if (!key.input.activeFocus && !quiet.input.activeFocus) forceActiveFocus()
    }

    AppSettingsSection {
        c: p.c; title: "Printer"
        AppSettingsRow {
            c: p.c
            glyph: "printer"; title: "Printer address"
            note: p.locked ? p.lockedNote : "The address of OctoPrint, for example http://192.168.1.20:5000"
            below: AppSettingsField {
                id: address
                c: p.c; value: p.conf.address; valid: p.typed !== "" || !p.conf.address
                onTextChanged: p.problem("printer", "")
                enabled: p.read && !p.locked; opacity: enabled ? 1 : 0.45
                // Its key is the next thing to give, unless there is one and only the address was mended
                onAccepted: if (key.text || !p.changed) p.savePrinter(); else key.input.forceActiveFocus()
                keyFilter: e => { if (e.key === Qt.Key_Tab) { key.input.forceActiveFocus(); e.accepted = true } }
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "key-round"; title: "API key"
            // The one there is belongs to the saved address
            note: p.conf.key && (p.typed === p.conf.address || !p.typed) ? "Saved. Enter a new one to replace it." : "Make one in OctoPrint: Settings › Application Keys"
            below: AppSettingsField {
                id: key
                c: p.c; input.echoMode: TextInput.Password
                onTextChanged: p.problem("printer", "")
                enabled: p.read; opacity: enabled ? 1 : 0.45
                onAccepted: p.savePrinter()
                keyFilter: e => { if (e.key === Qt.Key_Backtab && address.enabled) { address.input.forceActiveFocus(); e.accepted = true } }
            }
        }
        // The two together, and how the printer answers
        AppSettingsRow {
            readonly property string wrong: p.problems.printer || (p.changed || !p.conf.address ? "" : p.fault)
            c: p.c
            glyph: "plug"; title: "Connection"
            tone: wrong && !p.asking ? "bad" : ""
            note: p.asking || !p.read || p.conf.address && !p.changed && ["", "unset"].includes(p.printer.state) ? "Asking the printer…" : wrong ? wrong : p.changed ? "The new address and key are not saved yet."
                : !p.conf.address ? "Enter the address and the key, then save them." : p.printer.state === "off" ? "OctoPrint answers. The printer is off." : "OctoPrint answers."
            AppButton { c: p.c; glyph: p.asking ? "loader-circle" : "check"; busy: p.asking; strong: true; label: "Save"; visible: p.changed || p.asking; enabled: !p.asking; onClicked: p.savePrinter() }
        }
    }
    AppSettingsSection {
        c: p.c; title: "Prints"
        AppSettingsRow {
            c: p.c
            glyph: "folder"; title: "Prints folder"
            tone: p.problems.folder ? "bad" : ""
            note: p.problems.folder || (p.locked ? p.lockedNote : "New prints are saved here. Earlier prints are not moved.")
            below: AppSettingsField {
                id: folder
                c: p.c; value: p.conf.library; valid: text.trim() !== ""
                enabled: p.read && !p.locked; opacity: enabled ? 1 : 0.45
                onTextChanged: p.problem("folder", "")
                onSaved: text => p.saveFolder(text)
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "moon"; title: "Quiet hours"
            tone: p.problems.quiet ? "bad" : ""
            note: p.problems.quiet || "If a print would finish during these hours, Forge suggests a later start. Leave empty to turn off."
            below: AppSettingsField {
                id: quiet
                c: p.c; value: p.hours
                enabled: p.read; opacity: enabled ? 1 : 0.45
                onTextChanged: p.problem("quiet", "")
                onSaved: text => p.saveQuiet(text)
            }
        }
    }
    AppSettingsSection {
        c: p.c; title: "Claude"
        AppSettingsRow {
            c: p.c
            glyph: "scan-eye"; title: "When Claude sees a failed print"
            tone: p.problems.sure ? "bad" : ""
            note: p.problems.sure || "When you turn on Claude’s watch for a print, pictures of the print and its model are sent to Claude."
            // A menu though there are three: side by side their words don't fit a narrow window
            AppSettingsChoice {
                c: p.c; menu: true; menuWidth: 220; enabled: p.read
                options: [{ id: "tell", name: "Only tell me" }, { id: "pause", name: "Pause the print" }, { id: "alarm", name: "Pause and sound an alarm" }]
                value: p.conf.guard_sure
                onChosen: id => p.change("sure", ["guard", "sure", id], d => p.keep({ guard_sure: d.sure }))
            }
        }
    }
}
