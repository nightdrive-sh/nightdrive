import QtQuick
import qs
import qs.kit

// View Source (⌘⌥U, #5077): the open message's whole source over the window, as its file has it (lib/source.py: the
// file mbsync fetched, as the server has it), headers first, in monospace. For where a mail came from (Received),
// whether it passed DKIM and SPF (Authentication-Results), its Message-ID, a list's List-* and the X-* headers.
// / or ⌘F finds in it (⏎ and n the next, ⇧⏎ and ⇧N the one before); the text selects with the mouse and ⌘C copies it;
// Copy headers (c) copies the header block, Save .eml (⌘S) the whole message to Downloads. A long message shows its first
// part only (source.py SHOW_BYTES), with a note: Save .eml has all of it. Esc closes (in the find field, back to the text
// first). The text never takes the keyboard, as the reading pane's (Thread.qml): the panel's keys stay with the panel.
FocusScope {
    id: root
    required property var win           // shell.qml's window: say, saved, look, mailer
    property Item behind: null          // the window's content, off while the panel shows
    property Item returnFocus: win.list // where the keys go back to once it closes (a message window: its thread)
    readonly property QtObject c: win.look
    property bool shown: false
    property var src: null              // source.py show's answer: { id, subject, headers, body, size, cut }
    property string error: ""
    readonly property string full: src ? src.headers + "\n\n" + src.body : ""
    property var hits: []               // where the words found start
    property int hit: -1
    anchors.fill: parent
    visible: shown
    z: 20

    Binding { target: root.behind; property: "enabled"; value: false; when: root.shown && root.behind !== null }

    // Of a thread's messages on show, the newest that isn't a draft (else the newest): the one the thread ends with
    function show(msgs) {
        const all = msgs || [], sent = all.filter(m => !m.draft)
        const m = sent.length ? sent[sent.length - 1] : all[all.length - 1]
        if (m) open(m.id); else win.say("Open a message first")
    }
    // ident: a message's id, or a thread's (thread:…: its newest)
    property int asked: 0               // the newest read: an earlier one's late answer is dropped
    function open(ident) {
        src = null; error = ""; hits = []; hit = -1; field.text = ""
        shown = true
        forceActiveFocus()
        const mine = ++asked
        win.mailer.python(script, ["show", ident], r => {
            if (!root.shown || mine !== root.asked) return
            if (r.error) root.error = r.error; else root.src = r
            flick.contentY = 0
        })
    }
    function close() { shown = false; asked++; if (returnFocus) returnFocus.forceActiveFocus() }
    readonly property string script: win.mailer.composer.replace(/compose\.py$/, "source.py")

    function copyHeaders() {
        if (!src) return
        clip.copy(src.headers + "\n")
        win.say("Headers copied")
    }
    function saveEml() {
        if (src) win.mailer.python(script, ["save", src.id], r => win.saved(r.error, r.path ? [r.path] : []))
    }

    // Every place the words are, without regard to case; the first one from where the view is goes first
    function find() {
        const w = field.text.toLowerCase()
        const all = []
        if (w) {
            const t = full.toLowerCase()
            for (let i = t.indexOf(w); i >= 0 && all.length < 5000; i = t.indexOf(w, i + w.length)) all.push(i)
        }
        hits = all
        if (!all.length) { hit = -1; srcText.deselect(); return }
        const top = srcText.positionAt(0, flick.contentY)
        const i = all.findIndex(p => p >= top)
        go(i < 0 ? 0 : i)
    }
    function go(i) {
        if (!hits.length) return
        hit = (i + hits.length) % hits.length
        srcText.select(hits[hit], hits[hit] + field.text.length)
        const r = srcText.positionToRectangle(hits[hit])
        if (r.y < flick.contentY || r.y + r.height > flick.contentY + flick.height)
            flick.contentY = Math.max(0, Math.min(r.y - flick.height / 3, flick.contentHeight - flick.height))
    }
    function scroll(dy) { flick.contentY = Math.max(0, Math.min(flick.contentY + dy, flick.contentHeight - flick.height)) }

    Keys.onPressed: e => {
        const k = e.key, mod = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (k === Qt.Key_Escape) close()
        else if (AppSelection.isCopy(e) || mod && k === Qt.Key_C) { if (srcText.selectedText) srcText.copy() }
        else if (k === Qt.Key_Slash || mod && k === Qt.Key_F) field.forceActiveFocus()
        else if (mod && k === Qt.Key_S) saveEml()
        else if (k === Qt.Key_C && !mod) copyHeaders()      // c copies in every app (kit/SharedKeys.js): here the headers
        else if (k === Qt.Key_N && !mod) go(hit + (e.modifiers & Qt.ShiftModifier ? -1 : 1))
        else if (k === Qt.Key_Down || k === Qt.Key_J) scroll(80)
        else if (k === Qt.Key_Up || k === Qt.Key_K) scroll(-80)
        else if (k === Qt.Key_Space || k === Qt.Key_PageDown || k === Qt.Key_PageUp)
            scroll((k === Qt.Key_PageUp || e.modifiers & Qt.ShiftModifier ? -1 : 1) * (flick.height - 60))
        else if (k === Qt.Key_Home) flick.contentY = 0
        else if (k === Qt.Key_End || e.text === "G") scroll(flick.contentHeight)
        else return
        e.accepted = true
    }

    Rectangle { anchors.fill: parent; color: root.c.solid }
    // Under the panel nothing takes a click or the wheel
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }
    ClipCopy { id: clip }

    Item {
        id: bar
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 24; rightMargin: 24 }
        height: 56
        Column {
            anchors { left: parent.left; right: buttons.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
            Text {
                width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                text: "Source"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
            }
            Text {
                width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                visible: text !== ""
                text: root.src ? (root.src.subject || "(no subject)") + "  ·  " + root.win.size(root.src.size) : ""
                color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }
        Row {
            id: buttons
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            spacing: 8
            AppButton { c: root.c; glyph: "copy"; label: "Copy headers"; keys: "c"; tip: "The header block, to the clipboard"; enabled: !!root.src; onClicked: root.copyHeaders() }
            AppButton { c: root.c; glyph: "download"; label: "Save .eml"; keys: "⌘S"; tip: "The whole message, to Downloads"; enabled: !!root.src; onClicked: root.saveEml() }
            AppButton { c: root.c; glyph: "x"; label: "Close"; keys: "Esc"; quiet: true; onClicked: root.close() }
        }
    }
    Item {
        id: findRow
        anchors { left: parent.left; right: parent.right; top: bar.bottom; leftMargin: 24; rightMargin: 24 }
        height: 40
        AppSearchField {
            id: field
            anchors { left: parent.left; right: count.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            c: root.c
            placeholder: "Find in the source   /  ⌘F"
            onEdited: root.find()
            onReturnPressed: root.go(root.hit + 1)
            onDownPressed: root.go(root.hit + 1)
            onEscapePressed: root.forceActiveFocus()
            Keys.onPressed: e => {
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && (e.modifiers & Qt.ShiftModifier)) { root.go(root.hit - 1); e.accepted = true }
                else if (e.key === Qt.Key_Up) { root.go(root.hit - 1); e.accepted = true }
            }
        }
        Text {
            id: count
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            textFormat: Text.PlainText
            text: !field.text ? "" : root.hits.length ? (root.hit + 1) + " of " + root.hits.length : "Not found"
            color: field.text && !root.hits.length ? root.c.danger : root.c.dim
            font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.c.divider }
    }
    // A long message is shown in part: says so, and where the rest is
    Item {
        id: noteBox
        anchors { left: parent.left; right: parent.right; top: findRow.bottom; leftMargin: 24; rightMargin: 24 }
        height: note.visible ? note.implicitHeight + 8 : 0
    }
    Text {
        id: note
        anchors { left: noteBox.left; right: noteBox.right; bottom: noteBox.bottom }
        visible: !!root.src && root.src.cut > 0 || root.error !== "" || !root.src
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        text: root.error ? root.error
            : !root.src ? "Reading the message…"
            : "Showing the first " + root.win.size(root.src.size - root.src.cut) + " of " + root.win.size(root.src.size) + ": Save .eml has the whole message"
        color: root.error ? root.c.danger : root.c.dim
        font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Flickable {
        id: flick
        anchors { left: parent.left; right: parent.right; top: noteBox.bottom; bottom: parent.bottom; topMargin: 12; leftMargin: 24; rightMargin: 12 }
        clip: true
        contentWidth: width
        contentHeight: srcText.implicitHeight + 24
        boundsBehavior: Flickable.StopAtBounds
        // A drag selects the text: the wheel and the touchpad scroll
        interactive: false
        WheelHandler { onWheel: w => root.scroll(-w.angleDelta.y) }
        TextEdit {
            id: srcText
            width: flick.width - 12
            readOnly: true
            selectByMouse: true
            activeFocusOnPress: false       // the keys stay with the panel (find, Esc, ⌘C)
            persistentSelection: true
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
            text: root.full
            color: root.c.body
            selectionColor: root.c.textSel
            selectedTextColor: root.c.textSelText
            font.family: root.c.mono; font.pixelSize: Theme.size.small
        }
    }
}
