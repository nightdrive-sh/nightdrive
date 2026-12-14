import QtQuick
import qs.kit

// A card's two buttons under what an app's Claude proposes, what it proposes and Dismiss (Mail's OfferThreads.qml and
// OfferReply.qml, #5133; Calendar's OfferCard.qml, #5132), with the keys' frame on the one ⏎ presses (the app's cards
// move it: keyAt 0 or 1, -1 when the keys are elsewhere).
Flow {
    id: root
    required property QtObject c
    property string glyph: ""
    property string label: ""
    property bool able: true            // there is something to accept
    property bool busy: false
    property string dismissLabel: "Dismiss"
    property int keyAt: -1
    signal accept()
    signal dismiss()
    function press() { if (busy) return; if (keyAt === 1) dismiss(); else if (able) accept() }
    spacing: 10
    component Frame: Rectangle {
        anchors.fill: parent; anchors.margins: -3
        radius: height / 2
        color: "transparent"
        border.width: 2
        border.color: root.c.title
    }
    AppButton {
        c: root.c
        strong: true
        enabled: root.able && !root.busy
        busy: root.busy
        glyph: root.busy ? "loader-circle" : root.glyph
        label: root.label
        maxWidth: root.width
        onClicked: root.accept()
        Frame { visible: root.keyAt === 0 }
    }
    AppButton {
        c: root.c
        quiet: true
        enabled: !root.busy
        label: root.dismissLabel
        onClicked: root.dismiss()
        Frame { visible: root.keyAt === 1 }
    }
}
