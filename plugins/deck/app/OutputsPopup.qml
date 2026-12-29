import QtQuick
import qs
import qs.kit

// The sound outputs, just above the player's speaker button: the same list as the Sound menu's (OutputList). A click
// anywhere else, on the button too, or Esc closes them. Its own file as an overlay over the whole window, apart from the
// player it opens from. It floats as the kit's AppMenu does (#4969): on AppFloatCard, the solid ground with the kit's
// radius and a soft shadow instead of an edge, and its title in AppMenu's quiet capitals.
Item {
    id: outputs
    readonly property bool ownsSwipe: true      // no going back under it (the kit's AppSwipeNav)
    required property var win
    required property Item speaker              // the button it opens above
    readonly property QtObject c: win.look
    visible: false
    // Where the button is, taken when the list opens (the window may have been resized since)
    property point at: Qt.point(0, 0)
    onVisibleChanged: {
        if (visible) at = speaker.mapToItem(outputs, speaker.width / 2, 0)
        else win.list.forceActiveFocus()
    }
    // Over everything, so the click that closes the list doesn't also reach what is under it
    MouseArea { anchors.fill: parent; onClicked: outputs.visible = false }
    AppFloatCard {
        c: outputs.c
        width: 320
        height: outCol.implicitHeight + 26
        x: Math.min(outputs.at.x + 28 - width, parent.width - width - 12)
        y: outputs.at.y - height - 12
        // Clicks between the rows stay on the list
        MouseArea { anchors.fill: parent }
        Column {
            id: outCol
            x: 10; y: 14
            width: parent.width - 20
            spacing: 8
            Text {
                leftPadding: 10; text: "Sound output"
                color: c.primary; font.family: c.font; font.pixelSize: Theme.size.caption
                font.capitalization: Font.AllUppercase; font.letterSpacing: 0.6
            }
            OutputList { active: outputs.visible; width: parent.width }
        }
    }
    Shortcut { enabled: outputs.visible; sequence: "Escape"; onActivated: outputs.visible = false }
}
