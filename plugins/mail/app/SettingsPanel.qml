import QtQuick
import qs
import qs.kit

// Mail's settings (⌘,, the gear by the sidebar's title, `nightmail settings`): General, the signature (SignatureSettings) and the sorting
// rules (RulesSettings) of the account shown. The last two are pages of their own, as one is a text of a few lines and the other a list that
// grows (#6270). shell.qml keeps the settings themselves (settings.json); the rows' and the sidebar's keys are the kit's (AppSettings)
AppSettings {
    id: root
    required property var win
    // Before Mail quits (Writing.composeEnded): a signature being written is saved first, and settled says when it is
    function saved() { return signature.kept() }
    signal settled()
    visible: win.showSettings
    c: win.look
    page: "general"
    pages: [{ id: "general", name: "General", glyph: "sliders-horizontal" },
            { id: "signature", name: "Signature", glyph: "signature" },
            { id: "sorting", name: "Sorting", glyph: "folder-input" }]
    onVisibleChanged: if (visible) page = "general"
    // The keys first: the signature's field is saved as it is left, and one out of sight would keep them
    onPicked: id => { forceActiveFocus(); page = id }
    onCloseAsked: win.showSettings = false
    keys: e => page === "sorting" && rules.key(e)

    AppSettingsSection {
        visible: root.page === "general"
        c: root.c
        AppSettingsRow {
            c: root.c
            glyph: "app-window"; title: "Open messages in"
            note: "For new messages and messages opened in their own window."
            AppSettingsChoice {
                c: root.c
                options: [{ id: "floating", name: "A floating window" }, { id: "tiled", name: "A tiled window" }]
                value: root.win.settings.composeFloats ? "floating" : "tiled"
                onChosen: id => root.win.setting("composeFloats", id === "floating")
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "mail-open"; title: "Show messages as"
            note: "Press T to switch while reading."
            AppSettingsChoice {
                c: root.c
                options: [{ id: "0", name: "Plain text" }, { id: "1", name: "Dark" }, { id: "2", name: "Original" }]
                value: String(root.win.settings.view)
                onChosen: id => root.win.setting("view", Number(id))
            }
        }
        AppSettingsRow {
            c: root.c
            glyph: "sparkles"; title: "Share with Claude"
            // Neither is picked before the first reply, which asks (Compose.qml)
            note: root.win.settings.claudeReads ? "Used when Claude writes a reply." : "Used when Claude writes a reply. Mail asks the first time."
            AppSettingsChoice {
                c: root.c
                options: [{ id: "thread", name: "The whole conversation" }, { id: "selection", name: "Only selected text" }]
                value: root.win.settings.claudeReads || ""
                onChosen: id => root.win.setting("claudeReads", id)
            }
        }
    }
    SignatureSettings {
        id: signature
        visible: root.page === "signature"
        c: root.c; win: root.win
        onFinished: root.forceActiveFocus()
        onSettled: root.settled()
    }
    RulesSettings {
        id: rules
        visible: root.page === "sorting"
        c: root.c; win: root.win; frame: root
    }
}
