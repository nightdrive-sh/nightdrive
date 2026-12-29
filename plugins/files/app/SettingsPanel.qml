import QtQuick
import qs
import qs.kit

// Files' settings (⌘,, the sidebar title's gear, `files settings`), one page of the kit's AppSettings. FilesSettings keeps the settings
// themselves (settings.json), shared by every window, so a change shows in all of them at once.
AppSettings {
    id: panel
    required property var win             // FilesWindow: settings, setting(), showSettings, look
    property bool up: false                // showSettings, once this is made (FilesPanels)
    visible: up
    c: win.look
    onCloseAsked: win.showSettings = false

    AppSettingsSection {
        c: panel.c
        AppSettingsRow {
            c: panel.c
            glyph: "rows-3"; title: "Row height"
            note: "Compact shows more files at once."
            AppSettingsChoice {
                c: panel.c
                options: [{ id: "normal", name: "Normal" }, { id: "compact", name: "Compact" }]
                value: panel.win.settings.layout
                onChosen: id => panel.win.setting("layout", id)
            }
        }
        // What asks: FileActions' trashPaths
        AppSettingsRow {
            c: panel.c
            glyph: "trash-2"; title: "Ask before moving to the trash"
            note: "⌘Z brings files back. Files always asks about Home’s own folders and the sidebar’s, and before deleting for good."
            AppSettingsChoice {
                c: panel.c
                options: [{ id: "always", name: "Always" }, { id: "keys", name: "Except ⌘⌫" }, { id: "never", name: "Never" }]
                value: panel.win.settings.trashAsk
                onChosen: id => panel.win.setting("trashAsk", id)
            }
        }
    }
}
