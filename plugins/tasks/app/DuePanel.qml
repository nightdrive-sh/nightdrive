import QtQuick
import Quickshell.Io
import qs
import qs.kit

// A task's due and priority in a panel over the window (#3874), as the old window's editor had them: the day typed
// the region's way (5.11.2026, 11/5/2026) or picked from the kit's month grid (AppDatePicker: a click, its glyph or ↓),
// or a word lib/when.py reads (today, fri, +3d); the time as is quickest (930, 2pm). Under them how cli.py reads the
// two, as they are typed. Later, Tomorrow, Next week and No due change it at once. Saved through TaskEdits, only what
// was changed, so a due another app wrote in its own zone stays as the file has it. ⏎ or ⌘⏎ saves, Esc leaves.
AppPanel {
    id: root
    required property var app           // the window: today
    required property var edits         // TaskEdits
    property var task: null
    property var before: ({})
    property string reading: ""
    property bool unreadable: false
    property string error: ""
    property bool busy: false
    visible: false
    cardWidth: Math.min(520, app.width - 24)
    spacing: 16

    function open(t) {
        if (!t) return
        task = t
        const due = t.due || ""
        before = { day: due ? Regional.format(due.slice(0, 10), "short") : "",
                   time: due.length > 10 ? Regional.time(due.slice(11, 16)) : "",
                   priority: t.priority || "normal" }
        dayField.text = before.day
        timeField.text = before.time
        priority.picked = before.priority
        error = ""
        busy = false
        visible = true
        readDue()
        dayField.input.forceActiveFocus()
    }
    function close() { if (!busy) visible = false }
    // ISO when the picker reads it as a day (the region's 11/5 isn't when.py's 11.5.), else the words as typed
    function dayValue() { return dayField.day || dayField.text }

    function save() {
        if (busy || !task) return
        const out = {}
        if (dayField.text !== before.day || timeField.text !== before.time) { out.day = dayValue(); out.time = timeField.text }
        if (priority.picked !== before.priority) out.priority = priority.picked
        if (!Object.keys(out).length) { close(); return }
        busy = true
        edits.save(task, out, (ok, err) => {
            busy = false
            if (ok) close(); else error = err
        })
    }
    // The buttons that change it at once, without the fields
    function now(run) { if (!task) return; run(task); busy = false; close() }

    // How the fields read, a moment after the typing stops: one python start per pause, not per key
    function readDue() { reader.running = false; pause.restart() }
    Timer { id: pause; interval: 250; onTriggered: if (root.visible) reader.running = true }
    Process {
        id: reader
        command: ["python3", root.app.helper, "when", "--json", "--day", root.dayValue(), "--time", timeField.text]
        stdout: StdioCollector { id: readOut }
        stderr: StdioCollector { id: readErr }
        onExited: code => {
            let d = null
            if (code === 0) try { d = JSON.parse(readOut.text) } catch (e) {}
            root.unreadable = !d
            root.reading = d ? (d.due ? "Due " + d.label : "No due date") : readErr.text.trim().split("\n").pop()
        }
    }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape) close()
        else if (ctrl && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_S)) save()
        else return
        e.accepted = true
    }

    Text {
        width: parent.width
        elide: Text.ElideRight
        text: root.task ? "#" + (root.task.number || "") + "  " + root.task.title : ""
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.demibold
    }
    // A Flow, so in a narrow window the reading goes under the fields rather than being cut to nothing
    Flow {
        width: parent.width
        spacing: 8
        AppDatePicker {
            id: dayField
            c: root.c; width: 180            // the hint's example, ISO's the longest: "today, fri, 2026-11-05"
            base: root.app.today
            label: "Due"; hint: "today, fri, " + Regional.example
            onTextChanged: root.readDue()
            onAccepted: root.save(); onEscaped: root.close()
        }
        AppField {
            id: timeField
            c: root.c; width: 86
            label: "at"; hint: Regional.h24 ? "930" : "2pm"
            onTextChanged: root.readDue()
            onAccepted: root.save(); onEscaped: root.close()
        }
        Item {
            width: Math.min(reading.implicitWidth, root.cardWidth - 80)
            height: y > 0 ? reading.implicitHeight : dayField.height
            Text {
                id: reading
                textFormat: Text.PlainText
                anchors.bottom: parent.bottom; bottomPadding: 8; leftPadding: 8
                width: parent.width
                elide: Text.ElideRight
                text: root.reading
                color: root.unreadable ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }
    }
    // Picked whole when the keys come to it, so typing replaces it ("today" → "fri", not "todayfri")
    Connections { target: dayField.input; function onActiveFocusChanged() { if (dayField.input.activeFocus) dayField.input.selectAll() } }
    Connections { target: timeField.input; function onActiveFocusChanged() { if (timeField.input.activeFocus) timeField.input.selectAll() } }
    Flow {
        width: parent.width
        spacing: 8
        AppButton { large: true; c: root.c; glyph: "alarm-clock"; label: "Later"; onClicked: root.now(t => root.edits.later(t)) }
        AppButton { large: true; c: root.c; glyph: "sunrise"; label: "Tomorrow"; onClicked: root.now(t => root.edits.later(t, "tomorrow")) }
        AppButton { large: true; c: root.c; glyph: "calendar"; label: "Next week"; onClicked: root.now(t => root.edits.later(t, "mon")) }
        AppButton {
            large: true
            c: root.c; quiet: true; glyph: "x"; label: "No due"
            visible: !!root.task && !!root.task.due
            onClicked: root.now(t => root.edits.clearDue(t))
        }
    }
    AppChips {
        id: priority
        c: root.c
        width: parent.width
        label: "Priority"
        segmented: true                 // one setting of three, as New task's Due (#4970)
        options: [{ id: "high", name: "High" }, { id: "normal", name: "Normal" }, { id: "low", name: "Low" }]
        onAccepted: root.save()
        onEscaped: root.close()
    }
    // Why a save failed, as the kit says trouble in a panel (AppNote, #4970); it goes with the next try
    AppNote {
        visible: root.error !== ""
        width: parent.width
        c: root.c
        closable: false
        text: root.error
    }
    // The answers as PrintPanel's (#4927, #4970): the kit's large pills with their keys as caps
    Row {
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            glyph: "check"; label: root.busy ? "Saving…" : "Save"; cap: "Ctrl⏎"
            onClicked: root.save()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: root.close()
        }
    }
}
