import QtQuick
import Quickshell
import Quickshell.Io
import "Format.js" as Format

// Files on the desktop's clipboard, shared with other apps: c / ⌘C and x / ⌘X offer them as files and as text at once
// (lib/clipboard.py, #3304), and the one who pastes picks: Files and Nautilus take x-special/gnome-copied-files (it says
// copy or cut), other file browsers and chats text/uri-list, a terminal or a text field the paths (text/plain), and
// Mail's message attaches them. Files remembers a cut too: pasted while those are still what the clipboard holds, they
// move, and the clipboard is cleared. p / ⌘V reads what is there: an archive's members, else
// x-special/gnome-copied-files, else text/uri-list.
QtObject {
    id: root
    required property var app              // the window: say(), ops
    required property QtObject shared       // shell.qml, whose cut every window shares: cut in one, pasted in another
    readonly property var cut: shared.cut   // the paths of the last cut, while the clipboard still holds them
    readonly property var cutSet: { const s = {}; for (const p of cut) s[p] = true; return s }

    // ClipCopier puts them there, a child of shell.qml so that closing the window doesn't stop it, and says Copied
    // (and keeps the cut) only once clipboard.py has the clipboard (#4722). The newest supersedes one still at work.
    // (shell.qml's copier: made in a window's context, it would lose its handlers with the window.) A paste waiting
    // for the one superseded waits for the newest instead.
    function copy(paths, isCut) {
        if (!paths.length) return
        let waiting = []
        if (shared.copying) { waiting = shared.copying.after; shared.copying.after = []; shared.copying.stop() }
        const s = shared, w = app, cutting = !!isCut, ps = paths.slice()
        const c = shared.copier.createObject(s, { paths: ps, isCut: cutting, after: waiting, done: (ok, why) => {
            if (ok) s.cut = cutting ? ps : []
            // The window may be gone by now: the toast is then nobody's
            try {
                w.say(ok ? (cutting ? "Cut " : "Copied ") + (ps.length === 1 ? Format.base(ps[0]) : ps.length + " items")
                         : "Not copied: " + why, !ok)
            } catch (e) {}
        } })
        shared.copying = c
        c.over.connect(() => { if (s.copying === c) s.copying = null })
    }

    // Reads the types on offer, then the one wanted; then copies or moves into the folder
    property string into: ""
    property bool members: false            // what is there is an archive's members (Archive.copy)
    readonly property Process types: Process {
        command: ["wl-paste", "--list-types"]
        stdout: StdioCollector {
            onStreamFinished: {
                const t = text.split("\n")
                const type = t.indexOf(root.app.archive.mime) >= 0 ? root.app.archive.mime
                           : t.indexOf("x-special/gnome-copied-files") >= 0 ? "x-special/gnome-copied-files"
                           : t.indexOf("text/uri-list") >= 0 ? "text/uri-list" : ""
                if (!type) { root.app.say("No files on the clipboard"); return }
                root.members = type === root.app.archive.mime
                reader.command = ["wl-paste", "--no-newline", "--type", type]
                reader.running = true
            }
        }
    }
    readonly property Process reader: Process {
        stdout: StdioCollector { onStreamFinished: root.pasted(text) }
    }
    function paste(folder) {
        // A c / x still taking the clipboard: p waits for it, or it would paste what was there before
        if (shared.copying) { shared.copying.after = shared.copying.after.concat([() => { try { paste(folder) } catch (e) {} }]); return }
        into = folder
        types.running = true
    }
    function pasted(text) {
        if (members) {                      // taken out of the archive, into the folder
            let d = null
            try { d = JSON.parse(text) } catch (e) {}
            if (d && d.archive && d.members && d.members.length) app.ops.extractMembers(d.archive, d.members, into)
            else app.say("No files on the clipboard")
            return
        }
        let lines = text.split(/\r?\n/).filter(l => l && !l.startsWith("#"))
        let op = "copy"
        if (lines[0] === "copy" || lines[0] === "cut") op = lines.shift()
        const paths = lines.map(Format.path).filter(p => p)
        if (!paths.length) { app.say("No files on the clipboard"); return }
        if (op === "cut" || (cut.length === paths.length && paths.every(p => cutSet[p]))) {
            app.ops.move(paths, into)
            shared.cut = []
            Quickshell.execDetached(["wl-copy", "--clear"])
        } else app.ops.copy(paths, into)
    }
}
