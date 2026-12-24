import QtQuick
import qs

// What stands at a setting's right end, by its kind (SettingsPage.qml): a choice's value, a switch, a slider with its
// value, a list's check, and the glyph that says what a click does. The switch and the check are the row's to turn: only
// the slider takes the pointer itself.
Item {
    id: root
    required property QtObject c
    property string kind
    property var row
    property var control
    property real room                  // the row's width
    readonly property bool sliding: kind === "slider"
    // The text beside the name: a hit's page, a choice's value or its option's name, a list row's detail
    readonly property string text: {
        if (kind === "hit") return row.where
        if (!control) return ""
        if (sliding) return control.muted ? "Muted" : control.text !== undefined ? control.text : Math.round(control.value * 100) + "%"
        if (kind === "terminal") return "In a terminal"
        if (kind === "text" && control.text === undefined) return control.secret ? "" : control.value || ""
        if (kind === "choice" && control.text === undefined) return (control.options.find(o => o.id === control.value) || {}).name || ""
        return (kind === "check" ? control.detail : control.text) || ""
    }
    readonly property bool binned: !!control && !!control.remove
    readonly property real binX: bin.x
    readonly property string glyph: control && control.mark ? control.mark : kind === "action" && control.opens ? "arrow-up-right"
        : kind === "text" && control && control.value === undefined && !control.secret ? ""        // it adds: there is nothing to edit
        : ({ elsewhere: "arrow-up-right", choice: "chevrons-up-down", page: "chevron-right", grid: "chevron-right", view: "chevron-right", text: "pencil", copy: "copy", terminal: "square-terminal",
                                       check: control && control.on ? "check" : "" })[kind] || ""
    readonly property bool glyphRoom: glyph !== "" || kind === "check"      // the unchecked keep the check's place
    implicitWidth: line.width
    implicitHeight: 24

    Row {
        id: line
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        Loader {
            active: root.sliding
            visible: active
            anchors.verticalCenter: parent.verticalCenter
            sourceComponent: Slider {
                width: Math.max(90, Math.min(240, root.room * 0.34))
                value: root.control ? root.control.value : 0
                dimmed: !!root.control && root.control.muted === true
                fillColor: root.c.primary
                trackColor: root.c.line
                onMoved: v => { if (!root.control.off) root.control.set(v) }
            }
        }
        Rectangle {
            visible: !!root.control && !!root.control.swatch
            anchors.verticalCenter: parent.verticalCenter
            width: 10; height: 10; radius: 5
            color: visible ? root.control.swatch : "transparent"
        }
        Text {
            visible: root.sliding || root.text !== ""
            anchors.verticalCenter: parent.verticalCenter
            width: root.sliding ? 44 : Math.min(implicitWidth, root.room * (root.kind === "check" ? 0.55 : 0.45))
            horizontalAlignment: Text.AlignRight
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: root.text
            color: root.kind === "hit" ? root.c.faint : root.control && root.control.danger ? root.c.danger : root.c.dim
            font.family: root.c.font; font.pixelSize: root.kind === "hit" ? Theme.size.small : Theme.size.body
        }
        Text {
            visible: root.glyphRoom
            anchors.verticalCenter: parent.verticalCenter
            width: 15
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: root.glyph ? Icons.g(root.glyph) : ""
            color: root.kind === "check" ? root.c.accent : root.c.faint
            font.family: root.kind === "check" ? Icons.family : Icons.familyLight; font.pixelSize: 15
        }
        Text {
            id: bin
            visible: root.binned
            anchors.verticalCenter: parent.verticalCenter
            width: 15
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: Icons.g("trash-2")
            color: root.c.faint
            opacity: root.control && root.control.off ? 0.5 : 1
            font.family: Icons.familyLight; font.pixelSize: 15
        }
        Toggle {
            visible: root.kind === "switch"
            enabled: false              // the whole row is the switch
            anchors.verticalCenter: parent.verticalCenter
            checked: !!root.control && root.control.on === true
            opacity: root.control && root.control.off ? 0.5 : 1
        }
    }
}
