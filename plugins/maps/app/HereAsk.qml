import QtQuick
import qs
import qs.kit

// Asked once, before where the computer is is first looked up: what goes to whom. No is remembered as well as yes (Prefs.locate),
// and the settings change either. Esc and a click outside answer nothing: it is asked again the next time.
AppPanel {
    id: root
    required property QtObject here
    signal closed()
    cardWidth: 460
    // Bound once it is in the window, which it is made for as it is wanted: the change to visible gives it the keys
    visible: false
    Component.onCompleted: visible = Qt.binding(() => here.service !== "")
    property bool was: false
    onVisibleChanged: { if (visible) forceActiveFocus(); else if (was) closed(); was = visible }
    function answer(e, yes) { if (!e.isAutoRepeat) here.answer(yes); e.accepted = true }
    onOutsideTapped: here.clear()
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) answer(e, true)
        else if (e.key === Qt.Key_Escape) { here.clear(); e.accepted = true }
        else if (e.text === "n") answer(e, false)
    }
    component Line: Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; font.family: root.c.font }
    Line { text: "Find your location?"; color: root.c.title; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold }
    Line {
        text: "Each time you ask, the names and IDs of nearby Wi\u2011Fi networks " + (root.here.modem ? "and the mobile network cell " : "") + "are sent to " + root.here.service + ", an outside service. Nothing is sent on a Wi\u2011Fi network you have linked to an address, such as home."
        color: root.c.text; font.pixelSize: Theme.size.body
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "locate-fixed"; label: "Find my location"; cap: "⏎"; onClicked: root.here.answer(true) }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "No"; cap: "n"; onClicked: root.here.answer(false) }
    }
}
