import QtQuick
import Quickshell
import Quickshell.Io

// Save as (⌘S ⇧⌘S, #5448): a copy of the open PDF where the desktop's file dialog says (zenity, as Mail's Save to),
// starting in ~/Downloads under the file's own name. Mostly for a PDF opened from Mail, which is a temporary file that
// goes. The dialog asks before replacing a file; the copy keeps the original's bytes (no re-saving through PDFium).
//   ask(path, given): given (tests, IPC) is the dialog's answer, without the dialog; said(text, danger) for the toast;
//   last: where the last copy went
QtObject {
    id: root
    signal said(string text, bool danger)
    onSaid: (t, danger) => told = t
    property string told: ""            // the last words said (tests)
    property string last: ""
    property string from: ""
    property string to: ""
    readonly property string home: Quickshell.env("HOME") || ""
    readonly property bool busy: dialog.running || copier.running

    function base(p) { return p.slice(p.lastIndexOf("/") + 1) }
    function ask(path, given) {
        if (!path || busy) return
        from = path
        if (given) { copy(given); return }
        dialog.command = ["zenity", "--file-selection", "--save", "--confirm-overwrite", "--title=Save a copy",
                          "--filename=" + home + "/Downloads/" + base(path)]
        dialog.running = true
    }
    function copy(dest) {
        // Only zenity's newline: a name typed with a space at its end is that name (trimming it would replace a
        // file the dialog never asked about, review)
        dest = dest.replace(/\r?\n$/, "")
        if (!dest) return
        if (dest === from) { said("That is the file itself", false); return }
        to = dest
        // cp keeps the bytes; --no-preserve so a read-only attachment's copy can be written to later
        copier.command = ["cp", "--no-preserve=mode,ownership", "--", from, dest]
        copier.running = true
    }

    readonly property Process dialog: Process {
        stdout: StdioCollector { id: picked }
        // 0: a path; 1: cancelled, nothing to say
        onExited: code => { if (code === 0) root.copy(picked.text) }
    }
    readonly property Process copier: Process {
        stderr: StdioCollector { id: copyErr }
        onExited: code => {
            if (code === 0) {
                root.last = root.to
                const h = root.home
                root.said("Saved to " + (h && root.to.startsWith(h + "/") ? "~" + root.to.slice(h.length) : root.to), false)
            } else root.said("It couldn't be saved: " + (copyErr.text.trim().replace(/^cp: /, "") || "cp failed"), true)
        }
    }
}
