import QtQuick
import qs
import qs.kit

// Podcasts' settings (⌘, or `podcasts settings`), one page of the kit's AppSettings: how far ← and → skip, and what is downloaded. Saved as
// each is changed. The files take room on this computer only; the settings are Nightdrive's shared ones (docs/sync.md).
AppSettings {
    id: p
    required property var win
    signal closed()
    visible: false
    readonly property var steps: [5, 10, 15, 30, 45, 60].map(n => ({ id: String(n), name: n + " s" }))
    readonly property int files: Object.keys(win.store.downloads).length
    readonly property real bytes: Object.values(win.store.downloads).reduce((n, b) => n + b, 0)
    function open() { visible = true }
    onCloseAsked: { visible = false; closed() }

    AppSettingsSection {
        c: p.c
        AppSettingsRow {
            c: p.c
            glyph: "rotate-ccw"; title: "Skip back"
            note: "How far ← goes."
            AppSettingsChoice {
                c: p.c
                menuWidth: 96
                options: p.steps
                value: String(p.win.skipBack)
                onChosen: id => p.win.prefs.set({ back: Number(id) })
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "rotate-cw"; title: "Skip forward"
            note: "How far → goes."
            AppSettingsChoice {
                c: p.c
                menuWidth: 96
                options: p.steps
                value: String(p.win.skipOn)
                onChosen: id => p.win.prefs.set({ on: Number(id) })
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "download"; title: "Download episodes"
            note: (p.win.keepsQueue ? "Episodes in Up Next are downloaded while Podcasts is open." : "Episodes play from the internet. Press W to download one for offline listening.")
                  + " Downloads are deleted after you listen to them."
                  + (p.files ? "\n" + (p.files === 1 ? "1 episode" : p.files + " episodes") + " downloaded, " + Math.max(1, Math.round(p.bytes / 1e6)) + " MB." : "")
            AppSettingsChoice {
                c: p.c
                options: [{ id: "hand", name: "Only when I choose" }, { id: "queue", name: "Everything in Up Next" }]
                value: p.win.keepsQueue ? "queue" : "hand"
                onChosen: id => p.win.prefs.set({ downloads: id })
            }
        }
    }
}
