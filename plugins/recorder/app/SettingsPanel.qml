import QtQuick
import qs
import qs.kit

// Recorder's settings (⌘, or `recorder settings`), one page of the kit's AppSettings: the folder recordings go to, whether a new one is
// transcribed at once, how well (settings.py's model) and the language spoken. Each change is saved as it is made (`recorder config KEY
// VALUE`, Store.setConfig). What the models are called and need installed is in README.md, not here; one that isn't installed says so.
AppSettings {
    id: p
    required property var store
    signal closed()
    visible: false
    onCloseAsked: close()

    readonly property var conf: store.config
    readonly property var picked: store.models[conf.model] || {}

    function open() { store.readSettings(); visible = true }
    function close() { forceActiveFocus(); visible = false; closed() }     // the keys leave the folder's field first, which saves it

    AppSettingsSection {
        c: p.c
        AppSettingsRow {
            c: p.c
            glyph: "folder"; title: "Save recordings in"
            below: AppSettingsField {
                id: folder
                c: p.c
                value: p.conf.folder || "~/Recordings"
                valid: text.trim() !== ""
                onSaved: text => { const f = text.trim(); if (f !== value) p.store.setConfig("folder", f); else folder.text = value }
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "captions"; title: "Transcribe new recordings automatically"
            note: "Transcripts are saved next to the recording as text files."
            AppSettingsSwitch { c: p.c; on: !!p.conf.transcribe_on_save; onToggled: p.store.setConfig("transcribe_on_save", !on) }
        }
        AppSettingsRow {
            c: p.c
            glyph: "gauge"; title: "Transcription quality"
            tone: p.picked.missing ? "warn" : ""
            note: p.picked.about || ""
            AppSettingsChoice {
                c: p.c
                options: ["parakeet", "medium", "whisper"].map(m => ({ id: m, name: (p.store.models[m] || {}).label || m }))
                value: p.conf.model || ""
                onChosen: id => p.store.setConfig("model", id)
            }
            below: AppNote {
                x: 33; width: parent.width - x
                c: p.c
                tone: Theme.caution; glyph: "circle-alert"
                closable: false; selectable: true
                text: p.picked.missing || ""
            }
        }
        // Fast can't be told the language; the others can, and guess worse on their own
        AppSettingsRow {
            visible: p.conf.model === "whisper" || p.conf.model === "medium"
            c: p.c
            glyph: "languages"; title: "Spoken language"
            note: "Transcription is faster and more accurate when you choose the language."
            AppSettingsChoice {
                c: p.c
                options: [{ id: "auto", name: "Detect automatically" }, { id: "fi", name: "Finnish" }, { id: "en", name: "English" }]
                value: p.conf.language || ""
                onChosen: id => p.store.setConfig("language", id)
            }
        }
    }
}
