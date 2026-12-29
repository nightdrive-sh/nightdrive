import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords
import "SettingsWords.js" as SettingsWords

// How much of the library this computer may keep, asked where it is turned on or changed, with what that would mean drawn as it is typed: a limit
// under what always stays (videos and raw files) can't be met, and that is said before anything is on. Without s only the limit is asked
Column {
    id: root
    required property QtObject c
    property var s: null                    // `photos cloud status`
    property string answers: "Save"
    signal answered(real limit)
    signal givenUp()
    readonly property alias input: field.input
    // One set in a terminal may be of megabytes, and the field has whole gigabytes: untouched, it stays as it is, and that is said
    property real base: 0
    property string shown: ""
    property bool typed: false
    readonly property bool kept: !typed && field.text === shown
    readonly property real limit: kept ? base : field.ok ? field.read * 1e9 : 0
    readonly property var split: s && s.not_photos && limit ? SettingsWords.split(s, limit) : null
    function begin(bytes) { base = bytes; shown = String(Math.max(1, Math.round(bytes / 1e9))); field.text = shown; typed = false }
    function answer() { if (limit > 0) answered(limit) }
    x: 33; width: parent ? parent.width - x : 0
    topPadding: 8; bottomPadding: 8
    spacing: 14

    Flow {
        width: parent.width
        spacing: 10
        component Word: Text { height: 32; verticalAlignment: Text.AlignVCenter; textFormat: Text.PlainText; font.family: root.c.font; font.pixelSize: Theme.size.text; color: root.c.text }
        Word { text: "Use at most" }
        AppStepper { id: field; width: 130; c: root.c; from: 1; to: 100000; onAccepted: root.answer(); onEscaped: root.givenUp() }
        Word { text: root.s ? "GB on this computer" : "GB for opened photos" }
    }
    Connections { target: field.input; function onTextEdited() { root.typed = true } }
    AppSettingsText { visible: root.kept && root.base % 1e9 !== 0; c: root.c; text: "The limit is now " + CloudWords.size(root.base) + ". It stays so unless you change it." }
    AppSettingsBar {
        visible: root.split !== null
        width: parent.width
        c: root.c
        all: root.split ? root.split.fixed + root.split.stay + root.split.go : 1
        parts: root.split ? [{ look: "quiet", value: root.split.fixed }, { look: "main", value: root.split.stay }, { look: "ghost", value: root.split.go }] : []
    }
    Column {
        visible: root.split !== null
        width: parent.width
        spacing: 5
        Repeater {
            model: !root.split ? [] : [["quiet", "Videos and raw files (always stay here)", root.split.fixed], ["main", root.split.low ? "Photos that stay here" : "Newest photos (stay here)", root.split.stay],
                                       ["ghost", (root.split.low ? "All photos" : "Oldest photos") + " (only in the cloud)", root.split.go]]
            AppSettingsBarKey { required property var modelData; width: root.width; c: root.c; look: modelData[0]; text: modelData[1]; amount: modelData[2] ? CloudWords.size(modelData[2]) : "0 GB" }
        }
    }
    AppNote {
        width: parent.width
        c: root.c; closable: false; selectable: true
        tone: Theme.caution
        text: root.split && root.split.low ? CloudWords.size(root.limit) + " is too little. Videos and raw files always stay here, and they take " + CloudWords.size(root.split.fixed) + ". All your photos would be only in the cloud." : ""
    }
    AppSettingsText { visible: root.split !== null && !root.split.now; c: root.c; text: "Nothing is removed now. Your photos already fit." }
    AppSettingsText { visible: root.s !== null; c: root.c; text: "Photos that are only in the cloud still show here, and are downloaded when you open them. Keep another backup too: the cloud has the only full copy of them." }
    Row {
        anchors.right: parent.right
        spacing: 8
        AppButton { c: root.c; quiet: true; large: true; label: "Cancel"; cap: "Esc"; onClicked: root.givenUp() }
        AppButton { enabled: root.limit > 0; c: root.c; strong: true; large: true; label: root.answers; cap: "⏎"; onClicked: root.answer() }
    }
}
