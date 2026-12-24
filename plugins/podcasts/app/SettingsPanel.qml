import QtQuick
import qs
import qs.kit

// Podcasts' settings (⌘, or `podcasts settings`): how far ← and → go, and what is downloaded. Saved as each is changed.
// The files take room on this computer only; the settings are Nightdrive's shared ones (docs/sync.md).
AppPanel {
    id: p
    required property var win
    signal closed()
    visible: false
    cardWidth: Math.min(520, parent ? parent.width - 32 : 520)
    spacing: 20
    readonly property var steps: [5, 10, 15, 30, 45, 60]
    readonly property int files: Object.keys(win.store.downloads).length
    readonly property real bytes: Object.values(win.store.downloads).reduce((n, b) => n + b, 0)
    function open() { visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }
    function turn(now, by) { return steps[(Math.max(0, steps.indexOf(now)) + by + steps.length) % steps.length] }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape || e.key === Qt.Key_Comma && (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) close()
        else if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) return
        else if (e.text === "b") win.prefs.set({ back: turn(win.skipBack, 1) })
        else if (e.text === "o") win.prefs.set({ on: turn(win.skipOn, 1) })
        else if (e.text === "u") win.prefs.set({ downloads: win.keepsQueue ? "hand" : "queue" })
        else return
        e.accepted = true
    }

    component Name: Text { textFormat: Text.PlainText; color: p.c.text; font.family: p.c.font; font.pixelSize: Theme.size.body }
    component Note: Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: p.c.faint; font.family: p.c.font; font.pixelSize: Theme.size.small }

    Text { text: "Settings"; color: p.c.title; font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
    Column {
        z: 3
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Back, seconds" } KeyCap { c: p.c; keys: "b" } }
        AppSegments {
            c: p.c
            options: p.steps.map(n => ({ label: String(n) }))
            current: p.steps.indexOf(p.win.skipBack)
            onPicked: i => p.win.prefs.set({ back: p.steps[i] })
        }
    }
    Column {
        z: 2
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "On, seconds" } KeyCap { c: p.c; keys: "o" } }
        AppSegments {
            c: p.c
            options: p.steps.map(n => ({ label: String(n) }))
            current: p.steps.indexOf(p.win.skipOn)
            onPicked: i => p.win.prefs.set({ on: p.steps[i] })
        }
    }
    Column {
        z: 1
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Downloads" } KeyCap { c: p.c; keys: "u" } }
        AppSegments {
            c: p.c
            options: [{ label: "By hand" }, { label: "What is in Up Next" }]
            current: p.win.keepsQueue ? 1 : 0
            onPicked: i => p.win.prefs.set({ downloads: i ? "queue" : "hand" })
        }
        Note {
            text: (p.win.keepsQueue ? "Up Next comes to this computer while Podcasts is open, to play without a network." : "Episodes play straight from the web; w downloads one, to play without a network.")
                  + " A download goes once it is heard."
        }
        Note {
            visible: p.files > 0
            text: (p.files === 1 ? "1 episode" : p.files + " episodes") + " on this computer now, " + Math.max(1, Math.round(p.bytes / 1e6)) + " MB."
        }
    }
    AppButton {
        c: p.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: p.close()
    }
}
