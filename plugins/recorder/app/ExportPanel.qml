import QtQuick
import Quickshell.Io
import qs
import qs.kit

// Export (e): the recording as MP3, M4A, FLAC or Opus, made beside its WAV (`recorder export NAME FORMAT`, lib/export.py,
// which also names the formats). ↑ ↓ or the format's first letter move, ⏎ or a click exports, Esc closes. One made
// already says so, and is made again. The export runs in its own process, so recording keys go on meanwhile; the
// panel stays until it is done, and the window says how it went (exported, failed).
// With several marked (#4128) the panel is the same, one format for them all: each is exported in turn beside its own
// WAV, as one is, so a recording's files stay together (a rename or the trash takes its exports along); the row counts
// them as it goes, and one that fails doesn't stop the rest.
// The answers are the kit's large AppButtons with their keys as caps, as Files' Print panel's (#4927, #4973); the
// formats stay kit rows rather than an AppSelect, as each says what it is and shows the export's progress.
AppPanel {
    id: p
    required property var store
    signal exported(var results)              // export --json's answers, one per recording
    signal failed(string text)
    property var recs: []                     // the recordings to export: the picked one, or the marked ones
    readonly property var rec: recs.length ? recs[0] : null
    property int cursor: 0
    property var formats: []                  // [{ format, label, about }]
    property var pending: []                  // the names still to export, one process each
    property var results: []                  // export --json's answers so far
    property var failures: []                 // and the errors
    readonly property bool busy: runner.running || pending.length > 0
    readonly property int doneCount: results.length + failures.length
    cardWidth: Math.min(440, parent ? parent.width - 32 : 440)
    visible: false

    function open(r) { if (r) openAll([r]) }
    function openAll(list) {
        if (!list || !list.length || busy) return
        recs = list
        if (!formats.length) lister.running = true
        visible = true
        forceActiveFocus()
    }
    function close() { if (!busy) visible = false }
    // Made already: for several, only when every one has it
    function made(fmt) { return recs.length > 0 && recs.every(r => r.exports.some(e => e.endsWith("." + fmt))) }
    function choose(i) {
        if (busy || !recs.length || i < 0 || i >= formats.length) return
        cursor = i
        results = []; failures = []
        pending = recs.map(r => r.name)
        next()
    }
    function next() {
        if (!pending.length) { finish(); return }
        runner.command = [store.command, "export", "--json", "--", pending[0], formats[cursor].format]
        pending = pending.slice(1)
        runner.running = true
    }
    // All through: the window told; the panel closes unless one failed, so it can be tried again
    function finish() {
        store.refresh()
        if (results.length) exported(results)
        if (failures.length)
            failed(failures.length === 1 && recs.length === 1 ? failures[0]
                   : failures.length + " of " + recs.length + " couldn't be exported: " + failures[0])
        else visible = false
    }
    onOutsideTapped: close()

    Keys.onPressed: e => {
        const k = e.key
        const letter = formats.findIndex(f => f.format[0] === e.text)
        if (k === Qt.Key_Down || k === Qt.Key_J) cursor = Math.min(formats.length - 1, cursor + 1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) cursor = Math.max(0, cursor - 1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) choose(cursor)
        else if (k === Qt.Key_Escape) close()
        else if (letter >= 0) cursor = letter
        else return
        e.accepted = true
    }

    Process {
        id: lister
        command: [p.store.command, "export", "formats", "--json"]
        stdout: StdioCollector { onStreamFinished: { try { p.formats = JSON.parse(text) } catch (e) {} } }
    }
    Process {
        id: runner
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            if (code === 0) { try { p.results = p.results.concat([JSON.parse(out.text)]) } catch (e) {} }
            else p.failures = p.failures.concat([err.text.trim() || "The export failed."])
            p.next()
        }
    }

    Text {
        width: parent.width
        elide: Text.ElideRight; textFormat: Text.PlainText
        text: "Export " + (p.recs.length > 1 ? p.recs.length + " recordings" : p.rec ? p.rec.name : "")
        font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        color: p.c.title
    }
    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: p.formats
            AppRow {
                required property var modelData
                required property int index
                width: parent.width
                implicitHeight: 44
                c: p.c
                selected: index === p.cursor
                TapHandler { onTapped: p.choose(index) }
                Text {
                    id: label
                    anchors.left: parent.left; anchors.leftMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    width: 54
                    text: modelData.label
                    font.family: p.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: p.c.title
                }
                Text {
                    anchors.left: label.right; anchors.leftMargin: 8
                    anchors.right: mark.left; anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: modelData.about
                    font.family: p.c.font; font.pixelSize: Theme.size.small
                    color: p.c.dim
                }
                Text {
                    id: mark
                    anchors.right: parent.right; anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: p.busy && index === p.cursor ? (p.recs.length > 1 ? "Exporting " + (p.doneCount + 1) + "/" + p.recs.length + "…" : "Exporting…")
                        : p.made(modelData.format) ? Icons.g("check") : ""
                    font.family: p.busy && index === p.cursor ? p.c.font : Icons.family
                    font.pixelSize: p.busy && index === p.cursor ? Theme.size.small : 12
                    color: p.busy ? p.c.dim : p.c.accent
                }
            }
        }
    }
    Text {
        width: parent.width
        wrapMode: Text.Wrap
        text: (p.recs.length > 1 ? "Each saved beside its recording in " : "Saved beside the recording in ")
              + (p.store.folder || "~/Recordings").replace(/^\/home\/[^/]+/, "~") + "; one made already is made again."
        font.family: p.c.font; font.pixelSize: Theme.size.caption
        color: p.c.faint
    }
    Row {
        spacing: 8
        AppButton {
            c: p.c; large: true; strong: true; panelAnswer: true; enabled: !p.busy
            glyph: "file-output"; label: "Export"; cap: "⏎"
            onClicked: p.choose(p.cursor)
        }
        AppButton {
            c: p.c; large: true; panelAnswer: true; enabled: !p.busy
            glyph: "x"; label: "Cancel"; cap: "Esc"
            onClicked: p.close()
        }
    }
}
