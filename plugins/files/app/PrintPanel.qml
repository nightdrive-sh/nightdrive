import QtQuick
import qs
import qs.kit
import "Format.js" as Format
import "Printable.js" as Printable

// ⌘P and the preview's Print: the marked files, or the picked one, to a printer here (Dashboard #3689). The panel asks
// only what a print needs: the printer, as chips of those on this network now with this network's default picked
// (`nightdrive printers list`: one out of reach isn't there at all), the copies (↑ ↓ in the field count them), the
// pages for one file, and two-sided where the printer can (the last choice is kept, settings.json "printDuplex"). PDFs,
// pictures and texts go as they are, Office documents through LibreOffice when it is installed; what can't be
// printed (a folder, a sound, an archive) is left out with a word. ⏎ prints, Esc doesn't. PrintJobs does the sending.
AppPanel {
    id: root
    required property var app             // FilesWindow: marked, picked, inArchive, trashShown, settings, setting(), say()
    property var rows: []                 // what was asked for, printable or not
    readonly property var parts: Printable.split(rows, jobs.hasOffice)
    readonly property var printer: jobs.printers.find(p => p.name === chips.picked) || null
    readonly property bool oneFile: parts.ok.length === 1
    readonly property bool pagesOk: !oneFile || Printable.pagesOk(pages.text)
    readonly property bool ready: parts.ok.length > 0 && printer !== null && !jobs.loading && copiesOk && pagesOk
    readonly property int copies: parseInt(copiesField.text, 10)
    readonly property bool copiesOk: /^\d+$/.test(copiesField.text.trim()) && copies >= 1 && copies <= 99
    visible: false
    cardWidth: 460
    c: app.look
    onOutsideTapped: close()
    onVisibleChanged: if (!visible) app.toList()
    Keys.onEscapePressed: close()

    PrintJobs { id: jobs; app: root.app }
    // The printers come a moment after the panel: the default for this network picked once they do. None here, or
    // CUPS not answering: the fields go, and the panel keeps the keys for Esc
    Connections {
        target: jobs
        function onLoadingChanged() { if (!jobs.loading && !jobs.printers.length && root.visible) root.forceActiveFocus() }
        function onPrintersChanged() {
            if (jobs.printers.some(p => p.name === chips.picked)) return
            const d = jobs.printers.find(p => p.default) || jobs.printers[0]
            chips.picked = d ? d.name : ""
        }
    }

    function ask() {
        if (app.trashShown) return
        if (app.inArchive) { app.say("Take it out of the archive first (y, then p in a folder) to print it", true); return }
        const rs = app.marked.length ? app.marked : app.picked ? [app.picked] : []
        if (!rs.length) return
        // Office documents count as printable here: whether LibreOffice is there is known once the panel asks
        if (!Printable.split(rs, true).ok.length) {
            app.say(rs.length === 1 ? (rs[0].dir ? "A folder can't be printed: open it and pick the files"
                                                 : "“" + rs[0].name + "” isn't something to print: PDFs, pictures, texts and Office documents are")
                                    : "None of these can be printed: PDFs, pictures, texts and Office documents can", true)
            return
        }
        if (jobs.sending) { app.say("Still sending the last files to the printer"); return }
        rows = rs
        copiesField.text = "1"
        pages.text = ""
        chips.picked = ""
        jobs.printers = []
        jobs.refresh()
        visible = true
        copiesField.input.forceActiveFocus()
        copiesField.input.selectAll()
    }
    function close() { visible = false }
    function go() {
        if (!ready) return
        visible = false
        const duplex = printer.duplex === true && sides.on
        if (printer.duplex === true && app.settings.printDuplex !== sides.on) app.setting("printDuplex", sides.on)
        jobs.send(parts.ok.map(r => r.path), {
            printer: printer.name, label: jobs.label(printer), copies: copies, duplex: duplex,
            pages: oneFile ? pages.text.replace(/\s+/g, "") : ""
        })
        app.marks = ({})                  // done with them, as a compress is
    }
    function count(n) {
        const v = (copiesOk ? copies : 1) + n
        copiesField.text = String(Math.max(1, Math.min(99, v)))
    }

    Text {
        width: parent.width
        textFormat: Text.PlainText
        elide: Text.ElideMiddle
        text: root.parts.ok.length === 1 ? "Print “" + root.parts.ok[0].name + "”"
            : root.parts.ok.length ? "Print " + root.parts.ok.length + " files" : "Print"
        color: root.c.title; font.family: root.c.font; font.pixelSize: 15; font.weight: Font.Medium
    }
    // What stays behind, and why: a folder or a sound, or an Office document with no LibreOffice to turn it into a PDF
    Text {
        visible: root.parts.left.length > 0 && !jobs.loading
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        readonly property bool office: root.parts.left.some(r => !r.dir && Printable.kind(r.name) === "office")
        text: (root.parts.ok.length ? "Left out: " : "")
            + root.parts.left.slice(0, 3).map(r => r.name).join(", ")
            + (root.parts.left.length > 3 ? " and " + (root.parts.left.length - 3) + " more" : "")
            + (office ? (root.parts.ok.length ? ". " : ": ") + "Office documents print through LibreOffice, which isn't installed" : "")
        color: root.parts.ok.length ? root.c.faint : root.c.danger
        font.family: root.c.font; font.pixelSize: 11
    }

    // The printer: chips, or a line while they are looked for, when there are none, or when CUPS doesn't answer
    Text {
        visible: jobs.loading || jobs.printers.length === 0
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: jobs.loading ? "Looking for printers…"
            : jobs.error ? jobs.error
            : "No printers on this network. One that prints without a driver (AirPrint, IPP Everywhere) shows here once it is on and on the same network."
        color: jobs.loading ? root.c.dim : jobs.error ? root.c.danger : root.c.text
        font.family: root.c.font; font.pixelSize: 12
    }
    AppChips {
        id: chips
        visible: !jobs.loading && jobs.printers.length > 0
        c: root.c
        width: parent.width
        label: "Printer"
        options: jobs.printers.map(p => ({ id: p.name, name: jobs.label(p) }))
        onAccepted: root.go()
        onEscaped: root.close()
    }
    // The picked one's trouble, said before printing rather than after: out of paper, stopped, not answering
    Text {
        readonly property var p: root.printer
        visible: chips.visible && p !== null && (p.state !== "idle" && p.state !== "printing" || p.reasons.some(r => r.severity !== "report"))
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: !p ? "" : p.reasons.length ? p.reasons.map(r => r.text).join(", ")
            : p.state === "unreachable" ? "It doesn't answer just now" : p.state === "stopped" ? "It is stopped" : ""
        color: Theme.caution; font.family: root.c.font; font.pixelSize: 11
    }

    // Shown while the printers are looked for, so the copies can be typed at once; gone when none can take them
    Row {
        visible: jobs.loading || jobs.printers.length > 0
        width: parent.width
        spacing: 16
        AppField {
            id: copiesField
            c: root.c
            width: root.oneFile ? 110 : parent.width
            label: "Copies"
            keyFilter: e => {
                if (e.key === Qt.Key_Up) { root.count(1); e.accepted = true }
                else if (e.key === Qt.Key_Down) { root.count(-1); e.accepted = true }
            }
            onAccepted: root.go()
            onEscaped: root.close()
        }
        AppField {
            id: pages
            visible: root.oneFile
            c: root.c
            width: parent.width - copiesField.width - parent.spacing
            label: "Pages"
            hint: root.pagesOk ? "empty: all · 1-3, 5" : "as 1-3, 5 or 8-"
            onAccepted: root.go()
            onEscaped: root.close()
        }
    }
    AppCheck {
        id: sides
        visible: chips.visible && root.printer !== null && root.printer.duplex === true
        c: root.c
        label: "Two-sided"
        on: root.app.settings.printDuplex === true
        onAccepted: root.go()
    }
    Row {
        spacing: 8
        AppPanelButton {
            c: root.c; label: "Print"; strong: true; keys: ["Enter"]
            opacity: root.ready ? 1 : 0.4
            onClicked: root.go()
        }
        AppPanelButton { c: root.c; label: "Cancel"; keys: ["Esc"]; onClicked: root.close() }
    }
}
