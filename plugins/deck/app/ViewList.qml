import QtQuick
import qs

// The view's rows (TrackRow each). The list keeps the keyboard, also while the sections show; what the keys do is in
// DeckKeys.qml.
ListView {
    id: list
    required property var win
    readonly property QtObject c: win.look
    readonly property var nav: win.nav
    readonly property var player: win.player
    readonly property var act: win.act

    onActiveFocusChanged: if (!activeFocus) nav.sectionsKeyed = false
    clip: true
    focus: true
    model: win.page.rows
    onModelChanged: currentIndex = Math.max(0, Math.min(nav.cursor, count - 1))
    boundsBehavior: Flickable.StopAtBounds
    highlightMoveDuration: 0
    spacing: 2
    // Inside the list, so rows scroll up to the line
    topMargin: win.listGap
    bottomMargin: 12
    TouchScroll { view: list }
    readonly property var row: win.page.rows[currentIndex]
    // The track numbers' column: as wide as the longest number here (12 tracks: two digits), or the
    // playing track's note
    TextMetrics { id: numberMetrics; font.family: c.font; font.pixelSize: Theme.size.caption; text: String(list.count) }
    readonly property real leadWidth: Math.max(Math.ceil(numberMetrics.advanceWidth), 14)
    delegate: TrackRow {}
    // An empty view: what it is in light text ("Nothing yet"), and what to do below it, quieter (the
    // part of the view's empty text after its first ": ")
    Column {
        id: emptyNote
        readonly property string empty: list.win.page.empty
        readonly property int cut: empty.indexOf(": ")
        visible: list.count === 0
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 420)
        spacing: 6
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: emptyNote.cut < 0 ? emptyNote.empty : emptyNote.empty.slice(0, emptyNote.cut)
            color: c.text; font.family: c.font; font.pixelSize: Theme.size.text
        }
        Text {
            visible: emptyNote.cut >= 0
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: emptyNote.cut < 0 ? "" : emptyNote.empty.slice(emptyNote.cut + 2).replace(/^./, ch => ch.toUpperCase())
            color: c.faint; font.family: c.font; font.pixelSize: Theme.size.body
        }
    }
}
