import QtQuick
import Quickshell
import qs
import QtQuick.Layouts
import Quickshell.Io
import qs.kit
import "Format.js" as Format

// The bar under Files' window when it is another app's Open or Save window (picker.qml, win.pickRequest): Save's name field,
// and Cancel and the app's button (Open, Save, or its own word). The rest is Files as it is: the sidebar, the keys, the
// preview. A narrow window puts the buttons on a line of their own under the name.
//
// Save: the name is picked without its ending, as Rename does; ⏎ in it saves into the folder on show, and a name
// that is there already asks first. A name with a / in it is a path (from the folder, or ~ and / as they are), and one
// that is a folder goes into it. Open: ⏎ on a file (or the button) takes the marked files, else the picked one; for a
// folder (directory) the picked folder, else the one on show. In the list ⏎ with no row picked is the app's button too
// when the folder on show is an answer (enter).
//
// The app's file types (its filters: lib/pickfilters.py gives each a regex) are a button at the buttons' left, a menu on
// a click (or ⌘T): the list shows the folders and the files of the type picked. In Save a new type takes the name's
// ending along when the type has one (*.png), as the Mac's Save does.
//
// It lies beside the sidebar, which runs down to the window's bottom, under the list and the preview only (#5560); its
// buttons and the name are the kit's page size (AppPrompt's).
Rectangle {
    id: bar
    required property QtObject c
    required property var app             // the FilesWindow
    required property Item behind         // what the question to replace a file dims and holds back
    readonly property var req: app.pickRequest
    readonly property bool saving: req !== null && req.mode !== "open"
    readonly property bool naming: req !== null && req.mode === "save"
    // The folder on show is itself an answer: Save, or a folder asked for. No row is picked there by itself then
    // (FilesWindow.settle), as ⏎ would go into it and not save (#6338)
    readonly property bool wantsFolder: saving || (req !== null && req.directory)
    readonly property bool small: width < 560
    readonly property alias field: nameField.input
    readonly property Item input: nameField.input   // the TextInput, as its functions name it
    readonly property var filters: req && req.filters ? req.filters : []
    property int filterIndex: 0
    readonly property var filter: filters[filterIndex] || null
    readonly property var filterRe: filter && filter.regex ? new RegExp(filter.regex, "i") : null
    // The rows the window shows (FilesWindow.rows): a folder always, a file when it is of the type picked
    function narrow(rows) { return filterRe ? rows.filter(r => r.dir || filterRe.test(r.name)) : rows }
    function setFilter(i) {
        if (i < 0 || i >= filters.length || i === filterIndex) return
        filterIndex = i
        const ending = filters[i].ending, name = input.text       // lib/pickfilters.py ending()
        if (naming && ending && name && !(filterRe && filterRe.test(name))) {
            const dot = name.lastIndexOf(".")
            input.text = (dot > 0 ? name.slice(0, dot) : name) + "." + ending
        }
    }
    function chooseFilter() {
        if (filters.length < 2) return
        types.open(typeButton, filters.map((f, i) => ({ text: f.name, detail: i === filterIndex ? "✓" : "", index: i })))
    }
    AppMenu {
        id: types
        c: bar.c
        title: "Show files of the type"
        menuWidth: 300
        onPicked: item => bar.setFilter(item.index)
        onClosed: if (bar.naming) bar.focusName(); else bar.app.toList()
    }
    Shortcut { sequences: ["Ctrl+T", "Meta+T"]; enabled: bar.filters.length > 1 && !types.shown; onActivated: bar.chooseFilter() }
    visible: req !== null
    implicitHeight: visible ? grid.implicitHeight + 2 * 12 : 0
    color: c.bg

    Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: bar.c.divider }

    GridLayout {
        id: grid
        anchors.fill: parent
        anchors.margins: 12
        anchors.leftMargin: 16; anchors.rightMargin: 16
        columns: bar.small ? 1 : 2
        columnSpacing: 16; rowSpacing: 10

        RowLayout {
            visible: bar.naming
            Layout.fillWidth: true
            Layout.maximumWidth: 640          // a name, not a line across a wide window
            spacing: 10
            Text { text: "Name"; color: bar.c.title; font.family: bar.c.font; font.pixelSize: Theme.size.text }
            // The kit's field (#4963), its label beside it in this row: the bar keeps to one line
            AppField {
                id: nameField
                Layout.fillWidth: true
                c: bar.c; large: true
                keyFilter: e => {
                    // ⌘C ⌘X (Ctrl+Insert, Ctrl+X): the field copies it itself, after this; the picker keeps it
                    // on the clipboard once it quits (picker.qml copied)
                    if ((e.matches(StandardKey.Copy) || e.matches(StandardKey.Cut)) && input.selectedText !== ""
                        && "copied" in bar.app.manager)
                        bar.app.manager.copied = input.selectedText
                    // Tab and ↓ go to the list; ⏎ and Esc come out as accepted and escaped
                    if (e.key === Qt.Key_Tab || e.key === Qt.Key_Down) { bar.app.toList(); e.accepted = true }
                }
                onAccepted: bar.accept()
                onEscaped: bar.cancel()
            }
        }
        Item { visible: !bar.naming; Layout.fillWidth: true }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            AppButton {
                id: typeButton
                visible: bar.filters.length > 1
                c: bar.c; large: true; glyph: "filter"; tipAlign: "left"
                // A long name ("Images (*.png, *.jpg, …)") is cut, so the buttons stay on one line
                readonly property string full: bar.filter ? bar.filter.name : ""
                label: full.length > (bar.small ? 16 : 28) ? full.slice(0, bar.small ? 15 : 27) + "…" : full
                tip: "File type: " + full; keys: "⌘T"
                onClicked: bar.chooseFilter()
            }
            // Cancel and the app's button have no tip: it covered them and only repeated the label (Esc, ⏎ are the dialog's
            // own keys, in the README). The File type button keeps its tip, which says what its cut label may not (#4319)
            AppButton { c: bar.c; large: true; label: "Cancel"; onClicked: bar.cancel() }
            AppButton {
                c: bar.c; large: true; strong: true
                label: bar.req && bar.req.accept ? bar.req.accept.replace("_", "") : bar.saving ? "Save" : "Open"
                onClicked: bar.accept()
            }
        }
    }

    // The name to start with, picked up to its ending, and the keys in the field
    Component.onCompleted: {
        const i = filters.findIndex(f => f.name === req.filter)
        if (i > 0) filterIndex = i
        if (naming) { input.text = req.name || ""; Qt.callLater(() => { focusName() }) }
    }
    // The answer with the type that was on, which the app may use for the file's format
    function answer(paths) { app.manager.answer(filters.length ? { paths: paths, filter: filterIndex } : { paths: paths }) }
    function focusName() {
        if (!naming) return false
        input.forceActiveFocus()
        const dot = input.text.lastIndexOf(".")       // a hidden file's leading dot isn't an ending
        input.select(0, dot > 0 ? dot : input.text.length)
        return true
    }

    function cancel() { app.manager.answer({ cancel: true }) }
    // Where the files go: the folder on show, which the trash, an archive or a search's results aren't
    function folderOk() {
        if (app.trashShown || app.inArchive) { app.say("Pick a folder to save in", true); return false }
        return true
    }
    // ⏎ in the list or the grid (FileKeys): whether it was the button's. With a filter on it isn't: its rows are what is
    // looked for, and may not have come yet
    function enter() {
        if (!wantsFolder || app.picked || app.filter) return false
        accept()
        return true
    }
    function accept() {
        if (!req) return
        if (req.mode === "open") return open(app.selection())
        if (!folderOk()) return
        if (req.mode === "saveFiles") return answer([app.path])
        const name = input.text.trim()
        if (!name) { focusName(); return }
        const p = name.startsWith("/") ? name : name.startsWith("~/") ? app.home + name.slice(1) : Format.join(app.path, name)
        checker.target = p
        checker.running = true
    }
    // What is at the name already: a folder goes in, a file asks first, nothing saves
    Process {
        id: checker
        property string target
        // Through unwire.py: a name with a Latin-1 byte (a folder so named) keeps it, which Qt drops from argv (#4900)
        command: ["python3", "-I", Quickshell.shellDir + "/kit/unwire.py"].concat(
            ["sh", "-c", '[ -d "$1" ] && echo dir || { [ -e "$1" ] && echo file; }; true', "-", target].map(Format.wire))
        stdout: StdioCollector {
            onStreamFinished: {
                const what = text.trim(), p = checker.target
                if (what === "dir") { bar.app.go(p, ""); input.text = ""; bar.focusName() }
                else if (what === "file") bar.askReplace(p)
                else bar.answer([p])
            }
        }
    }
    function askReplace(p) {
        replace.target = p
        replace.question = "Replace " + Format.base(p) + "?"
        replace.detail = "A file of that name is in " + app.tilde(Format.parent(p)) + ". Saving writes over it."
        replace.visible = true
    }
    AppConfirm {
        id: replace
        property string target
        parent: bar.app.contentItem
        c: bar.c; behind: bar.behind
        visible: false; action: "Replace"; glyph: "replace"
        onAnswered: ok => { visible = false; if (ok) bar.answer([target]); else bar.focusName() }
    }

    // Open: the files marked, else the one picked; a folder is gone into unless folders are what is asked for
    function open(paths) {
        const rows = app.rows.filter(r => paths.indexOf(r.path) >= 0)
        if (req.directory) {
            const dirs = rows.filter(r => r.dir).map(r => r.path)
            return answer(dirs.length ? (req.multiple ? dirs : dirs.slice(0, 1)) : [app.path])
        }
        if (rows.length === 1 && rows[0].dir) return app.go(rows[0].path, "")
        const files = rows.filter(r => !r.dir && r.member === undefined).map(r => r.path)
        if (!files.length) return
        answer(req.multiple ? files : files.slice(0, 1))
    }
    // ⏎ or a double click on a file (FilesWindow.openRow): Save takes its name, Open takes it
    function take(f) {
        if (f.member !== undefined) { app.say("Files in an archive can't be picked: take them out first (c, then p in a folder)", true); return }
        if (naming) { input.text = f.name; focusName() }
        else if (req.mode === "open") open(app.selection().indexOf(f.path) >= 0 ? app.selection() : [f.path])
    }
}
