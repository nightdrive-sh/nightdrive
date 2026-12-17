import QtQuick
import qs
import qs.kit

// The foot of a template's page (#4848): Settings, Add to the library and Print side by side, under the bed. A narrow
// window drops the keys' caps first, then the labels (the tips still say them).
Rectangle {
    id: bar
    required property QtObject c
    required property var page              // TemplatePage
    signal settings()
    readonly property bool narrow: width < 620
    readonly property bool tiny: width < 420
    implicitHeight: 64
    color: "transparent"
    Rectangle { width: parent.width; height: 1; color: bar.c.divider }

    Row {
        anchors.right: parent.right; anchors.rightMargin: bar.c.pad + 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        AppButton {
            c: bar.c; large: true; compact: bar.tiny
            glyph: "sliders-horizontal"; label: "Settings"; cap: bar.narrow ? "" : "e"
            tip: "Its sizes and text"; keys: "e"
            onClicked: bar.settings()
        }
        AppButton {
            visible: bar.page.canPrint
            c: bar.c; large: true; compact: bar.tiny
            glyph: "library"; label: "Add to the library"; cap: bar.narrow ? "" : "⌘⏎"
            tip: "Only to the library"; keys: "⌘⏎"
            enabled: bar.page.ready
            onClicked: bar.page.save(false)
        }
        AppButton {
            c: bar.c; large: true; strong: true
            glyph: bar.page.canPrint ? "printer" : bar.page.editing ? "check" : "library"
            label: bar.page.form.saving ? "Making it…" : bar.page.canPrint ? "Print" : bar.page.editing ? "Save" : "Add to the library"
            cap: bar.narrow || !enabled ? "" : "⏎"
            tip: bar.narrow ? label : ""; keys: "⏎"
            enabled: bar.page.ready
            onClicked: bar.page.go()
        }
    }
}
