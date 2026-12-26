import QtQuick
import qs
import qs.kit

// New task's question (TaskEdits.add): its title in the kit's prompt, ⏎ adds, ⇧⏎ adds and does it (#3922), ⌃⇧⏎ adds
// and opens its page (#4100), all as buttons under the field. Under the title its due (#3911): today, or the view's own day, as a button that opens the
// quick days of w (DueMenu: Today, Tomorrow…, Pick a day…, No due), Tab too, so it can be changed or taken away before
// the task is added. Nothing is saved until then: the menu and the month hand their pick back here. A picture pasted
// (⌘V) in the title's field (#3937) shows under it, kept in Tasks' own folder until the task is added, then attached
// to it (TaskEdits.add); Esc takes it away again. Made from an Inbox message (#3955, InboxDraft), the field starts with
// its title and the row with its pictures, its text goes in the note, and Archive it (on unless turned off) archives the
// message once the task is added. Text dropped in (TextDrop, #4274) is a draft too, without a message (no id): its first
// line the title, the others the note; dropped while the prompt is open, it goes into the field (insert).
Item {
    id: root
    required property QtObject c
    required property var edits         // TaskEdits: dayLabel
    property string today: ""
    property var due: null              // {day, time} or null: no due
    property var then: null
    property var alt: null
    property var opener: null
    property var toast: null
    property var draft: null            // InboxDraft's: the message the task is made from; or TextDrop's (no id)
    property bool archive: true         // and that message archived
    property bool answered: false
    readonly property bool shown: prompt.visible
    readonly property Item card: prompt.box     // framed while a drop would go into it (TextDrop)
    signal closed()
    anchors.fill: parent

    // What is typed and not added, for the disk (ViewKeep through TaskEdits, #5048)
    readonly property var typed: shown && (prompt.input.text.trim() !== "" || pastes.files.length) ? entry() : null
    // As a draft open() takes: files are the pictures already kept for it, not to be copied again as pictures are
    function entry() {
        return { title: prompt.input.text, due: due, pictures: [], files: pastes.files, id: draft ? draft.id || "" : "",
                 note: draft ? draft.note || "" : "", archive: archive,
                 hint: draft ? draft.hint || "" : "" }
    }
    property var taken: null            // the one just answered, should its add fail (TaskEdits.add)

    function setDue(d) { due = d }
    function open(title, due, then, alt, draft, opener) {
        // Already open with something typed or pasted (`tasks new --inbox ID`, `tasks new LIST` meanwhile, #4768): it
        // stays as it is, rather than its title and project being replaced and its pictures going to the other task
        if (shown && (prompt.input.text.trim() !== "" || pastes.files.length)) {
            if (toast) toast.show("New task is open: add it or close it (Esc) first")
            prompt.input.forceActiveFocus()
            return false
        }
        root.due = due
        root.then = then
        root.alt = alt
        root.opener = opener || null
        root.answered = false
        root.draft = draft || null
        root.archive = !draft || draft.archive !== false
        // Dropped text keeps its words, the cursor before them for the user's own; an Inbox title is picked whole
        prompt.ask(title, draft ? draft.title : "", text => { if (text) root.then(text, root.due, root.take()) },
                   draft && !draft.id ? 0 : -1, draft && draft.hint || "",
                   text => { if (text) root.alt(text, root.due, root.take()) },
                   text => { if (text) root.opener(text, root.due, root.take()) })
        if (draft && draft.files) pastes.files = draft.files
        if (draft && draft.pictures.length) pastes.drop(draft.pictures)
        return true
    }
    // Text dropped on the window while the prompt is open: put in the field where the cursor is, on one line
    function insert(text) {
        const f = prompt.input
        const t = String(text || "").replace(/\s+/g, " ").trim()
        if (!t) return
        const at = f.cursorPosition
        const before = f.text.slice(0, at), after = f.text.slice(at)
        const add = (before && !/\s$/.test(before) ? " " : "") + t + (after && !/^\s/.test(after) ? " " : "")
        f.insert(at, add)
        f.forceActiveFocus()
    }
    // Files dropped on the window while the prompt is open (TextDrop, #4290): under the field, as a paste
    function dropFiles(paths) { pastes.drop(paths); prompt.input.forceActiveFocus() }
    // The pictures' paths go with the new task, the row empties without removing them
    function take() {
        answered = true
        taken = entry()
        const paths = pastes.files.map(f => f.path)
        pastes.files = []
        return paths
    }
    function label() {
        if (!due) return "No due"
        return edits.dayLabel(due.day, today) + (due.time ? " " + due.time : "")
    }
    function pickDue() {
        // The menu reads a task: this one is a draft with only its day
        dueMenu.open(dueButton, { due: due ? due.day : "" }, d => root.due = d)
    }
    function back() { if (prompt.visible && !popup.shown) prompt.input.forceActiveFocus() }

    AppPrompt {
        id: prompt
        c: root.c
        okLabel: "Add"
        altLabel: "Add and do"
        thirdLabel: "Add and open"
        onClosed: { if (!root.answered) pastes.discard(); root.closed() }
        paste: (field, e) => {
            if (!pastes.isPaste(e)) return false
            pastes.paste(field)
            return true
        }
        hold: pasteRunner.busy
        // The field passes on the keys it doesn't use: Tab opens the due's days
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Tab) return
            root.pickDue()
            e.accepted = true
        }

        Row {
            spacing: 10
            AppButton {
                id: dueButton
                c: root.c
                glyph: "calendar"
                label: root.label()
                quiet: !root.due
                tip: "Change the due"
                keys: "Tab"
                tipAlign: "left"
                onClicked: root.pickDue()
            }
            AppButton {
                visible: !!root.draft && !!root.draft.id
                c: root.c
                glyph: root.archive ? "square-check" : "square"
                label: "Archive the message"
                quiet: !root.archive
                tip: "Out of Inbox once the task is added, its #N left on it"
                tipAlign: "left"
                onClicked: root.archive = !root.archive
            }
        }
        Text {
            visible: text !== ""
            width: parent.width
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: !root.draft ? ""
                  : !root.draft.id ? (root.draft.note ? "Its note: the other lines dropped"
                                    : root.draft.pictures.length ? "The files dropped go with it" : "")
                  : (root.draft.note ? "Its note: the message's text" : "The message has no text for a note")
                    + (root.draft.pictures.length ? ", its pictures attached" : "")
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.dim
        }
        ClaudePaste {
            id: pastes
            width: parent.width
            cli: pasteRunner
            c: root.c
            toast: root.toast
            onPasted: if (!root.shown) discard()    // Esc came before it
        }
    }
    Cli { id: pasteRunner }
    // Both with their left edge at the due button's (#5010): on a task's page they hang from bare text instead
    DuePopup { id: popup; c: root.c; edits: root.edits; offsetX: 0; onClosed: Qt.callLater(root.back) }
    DueMenu {
        id: dueMenu
        c: root.c
        edits: root.edits
        popup: popup
        offsetX: 0
        today: root.today
        onClosed: Qt.callLater(root.back)
    }
}
