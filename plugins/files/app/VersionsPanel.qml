import QtQuick
import Quickshell
import qs
import qs.kit
import "Format.js" as Format
import "Versions.js" as Words

// ⇧V, or Previous Versions… in the menu: the backups that hold the picked file or folder (the folder on show with
// nothing picked), newest first, those that differ (#5042; Versions reads them, docs/backup.md). ⏎ restores one beside
// the present one, with its date in the name; ⌘⏎ puts it in the present one's place after asking, and that one goes to
// the trash. Space looks at it in the big preview. → goes into a folder as it was, where a file deleted since is first,
// and ⏎ puts it back. Esc closes, which also ends a look at a backup that doesn't answer; the window under the panel
// waits for nothing.
Item {
    id: root
    required property var app             // FilesWindow
    property Item behind: null
    readonly property alias model: model
    property bool configured: false       // whether there is a backup (FilesPanels)
    readonly property QtObject c: app.look
    readonly property var picked: model.picked
    anchors.fill: parent

    Versions { id: model; app: root.app }

    function ask() {
        if (app.trashShown || app.readOnly()) return
        if (app.marked.length > 1) { app.say("Previous versions are one file's or folder's at a time", true); return }
        const f = app.marked.length ? app.marked[0] : app.picked
        if (f) show(f.path); else askFolder()
    }
    function askFolder() { if (!app.trashShown && !app.readOnly()) show(app.path, true) }
    function show(p, inside) {
        if (app.pickRequest) return
        if (!configured) { app.say("Backup isn't set up: Settings › Backup", true); return }
        model.open(p, !!inside)
        panel.visible = true
        focusKeys()
    }
    function close() {
        panel.visible = false
        model.stop()
        if (looked) Quickshell.execDetached(["python3", app.helper, "member-clean", "--slot", slot])
        looked = false
        app.toList()
    }
    function focusKeys() { panel.forceActiveFocus() }
    function openRow() { if (picked) picked.dir ? model.into(picked) : look() }

    function restore(replace) {
        const f = picked
        if (!f) return
        if (replace && (!f.here || f.linked)) replace = false
        if (replace && !confirm.visible) {
            confirm.question = "Replace “" + f.name + "” with the one from " + Words.when(f.time, Regional.region) + "?"
            confirm.detail = "The present one goes to the trash" + (f.dir ? ", with what was made in it since and what the backup leaves out (caches, node_modules …)." : ".") + " Undo puts it back."
            confirm.visible = true
            return
        }
        close()
        app.ops.restoreVersion(f.snapshot, f.at, replace)
    }

    // The big preview over the versions: a QuickLook of its own, given the panel's rows as it is given the window's
    readonly property string slot: "v" + (Math.random().toString(36).slice(2, 12).replace(/[^a-z0-9]/g, "") || "w")
    property bool looked: false
    function look() { if (picked && !picked.dir) { looked = true; quick.toggle() } }
    function step(d) {
        const i = model.current + d
        if (i >= 0 && i < model.rows.length) { model.current = i; list.positionViewAtIndex(i, ListView.Contain) }
    }
    QtObject {
        id: shown
        readonly property var picked: root.picked
        readonly property int current: model.current
        readonly property var rows: model.rows
        readonly property string helper: root.app.helper
        readonly property var screen: root.app.screen
        readonly property QtObject archive: QtObject {
            function peek(row) {
                return ["python3", root.app.helper, "--wire", "version-peek", row.snapshot, Format.wire(row.at), "--slot", root.slot,
                        "--size", String(row.size || 0), "--long"]
            }
        }
        // Past the folders: there is nothing of theirs to fetch for a look
        function move(d) {
            for (let i = model.current + d; i >= 0 && i < model.rows.length; i += d)
                if (!model.rows[i].dir) { root.step(i - model.current); return }
        }
        function openPicked() {}
        function toList() { root.focusKeys() }
    }
    QuickLook { id: quick; c: root.c; app: shown }

    AppPanel {
        id: panel
        visible: false
        behind: root.behind
        c: root.c
        cardWidth: 720          // the four answers on a line
        spacing: 14
        onOutsideTapped: root.close()
        Keys.onPressed: e => {
            const k = e.key, t = e.text, cmd = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
            const enter = k === Qt.Key_Return || k === Qt.Key_Enter
            if (k === Qt.Key_Escape) root.close()
            else if (enter && e.isAutoRepeat) {}       // held since before the panel came: not an answer to it
            else if (enter && model.error) model.again()
            else if (enter) root.restore(cmd)
            else if (cmd) return
            else if (k === Qt.Key_Down || t === "j") root.step(1)
            else if (k === Qt.Key_Up || t === "k") root.step(-1)
            else if (k === Qt.Key_Home) root.step(-model.current)
            else if (k === Qt.Key_End || t === "G") root.step(model.rows.length - 1 - model.current)
            else if (k === Qt.Key_Right || t === "l") model.into(root.picked)
            else if (k === Qt.Key_Left || t === "h" || k === Qt.Key_Backspace) model.out()
            else if (k === Qt.Key_Space) root.openRow()
            else return
            e.accepted = true
        }

        Column {
            width: parent.width
            spacing: 4
            Text {
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: model.level ? "“" + Format.base(model.level.path) + "”, " + Words.when(model.level.time, Regional.region)
                                  : "Previous versions of “" + Format.base(model.path) + "”"
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
            }
            Text {
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: root.app.tilde(model.level ? model.level.path : Format.parent(model.path))
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }

        // A fixed place for the list, so the card doesn't jump as versions come
        Item {
            width: parent.width
            height: Math.max(114, Math.min(304, root.app.height - 330))
            ListView {
                id: list
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: root.model.rows
                // New rows as versions come: the picked one stays in sight rather than the list jumping to its top
                onModelChanged: Qt.callLater(() => { if (root.model.current > 0) list.positionViewAtIndex(root.model.current, ListView.Contain) })
                delegate: VersionRow { c: root.c; panel: root }
                TouchScroll { view: list }
            }
            AppEmpty {
                visible: !model.rows.length && (model.loading || model.error === "")
                anchors.centerIn: parent
                c: root.c
                title: model.loading ? "Looking in the backup…" : model.level ? "Empty folder" : "No earlier versions"
                text: model.loading || model.level ? "" : Words.none(model.end)
            }
        }
        // Under the list, the same line whether it says how far the look is or nothing: rows don't move as it ends
        Item {
            width: parent.width
            height: 20
            visible: !model.error
            AppProgress {
                visible: model.loading
                anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                width: 90
                c: root.c
                busy: !model.of || !model.looked
                value: model.of ? model.looked / model.of : 0
            }
            Text {
                anchors.left: parent.left; anchors.leftMargin: model.loading ? 102 : 0
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: model.loading ? (model.slow ? "No answer for a while: the backup is far away or slow. Esc stops."
                                                  : model.of && !model.level ? model.looked + " of " + model.of + " backups" : "Asking the backup")
                    : !model.level && model.end && model.rows.length ? Words.besides(model.end) : ""
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
            }
        }
        AppNote {
            visible: text !== ""
            width: parent.width
            c: root.c
            closable: false
            text: model.error
        }
        Flow {
            width: parent.width
            spacing: 8
            AppButton {
                visible: model.error !== ""
                c: root.c; large: true; strong: true; panelAnswer: true
                glyph: "refresh-cw"; label: "Try Again"; cap: "⏎"
                onClicked: { model.again(); root.focusKeys() }
            }
            AppButton {
                visible: !!root.picked && !model.error
                c: root.c; large: true; strong: true; panelAnswer: true
                glyph: "archive-restore"; label: root.picked && !root.picked.here ? "Put Back" : "Restore Beside"; cap: "⏎"
                onClicked: root.restore(false)
            }
            AppButton {
                visible: !!root.picked && !model.error && root.picked.here && !root.picked.linked && !root.picked.current
                c: root.c; large: true; panelAnswer: true
                glyph: "replace"; label: "Replace…"; cap: "Ctrl⏎"
                onClicked: root.restore(true)
            }
            AppButton {
                visible: !!root.picked && !model.error
                c: root.c; large: true; panelAnswer: true
                glyph: root.picked && root.picked.dir ? "folder-open" : "eye"
                label: root.picked && root.picked.dir ? "Look Inside" : "Quick Look"; cap: root.picked && root.picked.dir ? "→" : "Space"
                onClicked: { root.openRow(); if (!quick.open) root.focusKeys() }
            }
            AppButton {
                visible: model.level !== null
                c: root.c; large: true; quiet: true; panelAnswer: true
                label: "Back"; cap: "←"
                onClicked: { model.out(); root.focusKeys() }
            }
            AppButton {
                c: root.c; large: true; quiet: true; panelAnswer: true
                label: model.loading && !model.rows.length ? "Stop" : "Close"; cap: "Esc"
                onClicked: root.close()
            }
        }
    }
    // Over the panel, which stays under it: No goes back to the versions
    AppConfirm {
        id: confirm
        visible: false
        behind: panel
        c: root.c
        action: "Replace"
        glyph: "replace"
        onAnswered: ok => {
            if (ok) root.restore(true)
            visible = false
            if (panel.visible) root.focusKeys()
        }
    }
}
