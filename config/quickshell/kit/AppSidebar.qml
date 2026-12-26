import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import qs

// The sidebar on the window's left (or its right, atRight: Viewer's, #5458): the app's name (AppTitle) at the kit's size and place, what it holds (AppNavRow
// rows and AppNavSection headings, typically) in a column from contentTop down, on a ground a step up from the window's
// (Tasks', #3885). Put it first in the window's RowLayout and give it a Layout.preferredWidth. The title's line takes a
// few small things at its right (titleItems: a spinner, a badge, a button that shows only while the pointer is on the
// line, titleHovered). A line on its right; without a title it is a second pane beside the first (Notes' list), with no
// ground of its own.
// Rows that don't fit the window's height scroll up under the title, which stays, and fade out in the room below it
// (#5040), without a scrollbar (Jari's choices), and the picked one is brought into sight (AppNavRow tells: rowPicked). What stays at the bottom under them
// goes in foot (AppAccountBar). ownList: a sidebar whose rows are a ListView of its own, which scrolls itself.
Rectangle {
    id: root
    required property QtObject c
    property string title
    property int headerHeight: 62       // as high as the view's header beside it, so the two titles line up
    // Under the logo as in every app; a pane without one starts under its header's line
    property int contentTop: title !== "" ? c.rowsTop - (headed ? 16 : 0) : headerHeight + 13
    // The rows begin with a heading (AppNavSection), whose room over its capitals is a gap of its own: they start that
    // much higher, so the list sits as near the logo as the others' (Chat, Jari #5191)
    property bool headed: false
    property int bottomMargin: 18
    // The name's top. Not the app's to set, nor is its size (AppLook.logoSize): they are the same in every app (#5898)
    readonly property real titleY: c.logoTop
    readonly property real titleBottom: titleY + titleText.height
    property bool raised: title !== ""
    // A line under the header, level with the one under the view's header beside it: for a sidebar whose header line holds
    // a search (Notes' list), so the line runs on across the window under it
    property bool headerLine: false
    property alias spacing: column.spacing
    default property alias content: column.data
    property alias foot: footColumn.data
    property bool ownList: false
    // At the window's right edge, last in its RowLayout: the line goes on the sidebar's left side
    property bool atRight: false
    readonly property bool overflows: flick.interactive
    readonly property alias scrolledTo: flick.contentY   // a drag over the rows looks again when they move under it
    property alias titleItems: titleRow.data
    readonly property real titleItemsWidth: titleRow.width + titleRightMargin    // a field on the title's line stops short of them
    readonly property alias titleHovered: titleHover.hovered
    // The title items' right edge from the sidebar's: 10 by default; Tasks puts its gear in the rows' button column
    // (navButtonsRight), under which AppNavSection's + and AppNavRow's counts line up (#4014)
    property int titleRightMargin: 10
    readonly property int navButtonsRight: 1 + (c.compact ? 8 : 14) + 4     // the line, AppNavRow's inset, the + button's margin
    Layout.fillHeight: true
    // The raised ground, a little see-through so the window's background (and the wallpaper's tint) still shows
    color: raised ? Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.55) : "transparent"
    // Without a title (a second sidebar beside the first, as Notes' list), none: its first item can take the line
    AppTitle { id: titleText; visible: root.title !== ""; x: root.c.logoLeft; y: root.titleY; c: root.c; text: root.title }
    // Over the title, the line's full width so the hover covers it all; above the column (z), so a card one of the
    // items opens under it (Mail's "Not sent") lies over the rows
    Item {
        width: parent.width; height: root.headerHeight
        z: 2
        HoverHandler { id: titleHover }
        Row {
            id: titleRow
            anchors.right: parent.right; anchors.rightMargin: root.titleRightMargin
            // On the logo's line, where a list without a name has its search too (Notes'), so they stay put as it opens; a
            // sidebar with a ground and no name (Viewer's) has a header of its own
            y: root.title !== "" || !root.raised ? root.titleY + (titleText.height - height) / 2 : (parent.height - height) / 2
            spacing: 2
        }
    }
    // Scrolled rows fade out through a mask (the ground is see-through, so no overlay in its colour): none at the title,
    // whole from contentTop down
    Item {
        id: fadeMask
        anchors.fill: flick
        visible: false
        layer.enabled: flick.faded
        Rectangle {
            width: parent.width; height: flick.rise
            gradient: Gradient {
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 1; color: "black" }
            }
        }
        Rectangle { y: flick.rise; width: parent.width; height: parent.height - y; color: "black" }
    }
    Flickable {
        id: flick
        // The room between the title and the first row, which scrolled rows pass through
        readonly property real rise: root.title === "" || root.ownList ? 0 : Math.max(0, Math.round(root.contentTop - root.titleBottom - 2))
        readonly property bool faded: interactive && rise > 0 && contentY > 0
        layer.enabled: faded
        layer.effect: MultiEffect { maskEnabled: true; maskSource: fadeMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
        readonly property bool footed: footColumn.implicitHeight > 0
        // Under the last row: the sidebar's own margin, scrolled with the rows so they run to the window's edge; over a
        // foot only the rows' gap
        readonly property real under: footed ? column.spacing : root.bottomMargin
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: footed ? footColumn.top : parent.bottom }
        anchors.rightMargin: root.atRight ? 0 : 1      // beside the line
        anchors.leftMargin: root.atRight ? 1 : 0
        anchors.topMargin: root.contentTop - rise
        contentWidth: width
        contentHeight: rise + column.height + under
        // Only when the rows don't fit: else they are laid out and drawn as without a Flickable, to the sidebar's foot
        interactive: !root.ownList && rise + column.implicitHeight + under > height + 0.5
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        // A drag with the mouse is a row's (Tasks' projects, Files' places); the wheel, the touchpad and a finger scroll
        acceptedButtons: Qt.NoButton
        // A lower window keeps the picked row in sight, if it was there
        property real lastHeight: 0
        onHeightChanged: {
            const r = root.pickedRow, y = r ? r.mapToItem(flick, 0, 0).y : 0
            if (root.unshown || r && height < lastHeight && y > rise - 1 && y + r.height < lastHeight + 1) Qt.callLater(root.reveal)
            lastHeight = height
        }
        TouchScroll { view: flick; enabled: flick.interactive }
        ColumnLayout {
            id: column
            y: flick.rise
            width: flick.width
            readonly property real room: flick.height - flick.rise - flick.under
            height: root.ownList ? room : Math.max(implicitHeight, room)
            spacing: 2
        }
    }
    ColumnLayout {
        id: footColumn
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        anchors.rightMargin: root.atRight ? 0 : 1
        anchors.leftMargin: root.atRight ? 1 : 0
        anchors.bottomMargin: implicitHeight > 0 ? root.bottomMargin : 0
        spacing: column.spacing
    }

    // Whether a point of the window is over the rows' part: one scrolled out of sight still has its place under the
    // title or the foot, and takes no drop there
    function overRows(scenePos) {
        const p = flick.mapFromItem(null, scenePos.x, scenePos.y)
        return p.y >= flick.rise && flick.contains(p)
    }

    // The same point, moved to the nearest place where rows show: a drag past them goes to the first or last in sight
    function clampToRows(scenePos) {
        const p = flick.mapFromItem(null, scenePos.x, scenePos.y)
        return flick.mapToItem(null, p.x, Math.max(flick.rise, Math.min(flick.height, p.y)))
    }

    // A row dragged to the edge of what shows brings the rest (Maps' favourites)
    function scrollBy(d) { if (flick.interactive) flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + d)) }

    // The picked row into sight. fresh: the row was made picked, as when the app's model was read again: that is no new
    // pick, and doesn't take the sidebar back from where the user scrolled it.
    property string pickedLabel
    property Item pickedRow: null
    property bool unshown: false        // asked for, not scrolled to yet
    function rowPicked(row, fresh) {
        pickedRow = row
        // made again before it was shown: the new one stands for it
        if (fresh && row.label === pickedLabel && !unshown) return
        pickedLabel = row.label
        unshown = true
        Qt.callLater(reveal)
    }
    function reveal() {
        const row = pickedRow
        // A window still opening has no height yet, which would scroll any row to the top: once it has one
        unshown = !!row && flick.height < row.height
        if (!row || unshown) return
        column.ensurePolished()         // rows just made have no place, nor the column their height, before the layout's
        if (!flick.interactive) return
        const y = row.mapToItem(column, 0, 0).y, end = y + row.height       // at contentY y it is whole, under the fade
        // The last row takes the margin under it along
        const bottom = end > column.implicitHeight - row.height / 2 ? flick.contentHeight : flick.rise + end
        if (y < flick.contentY) flick.contentY = y
        else if (flick.rise + end > flick.contentY + flick.height) flick.contentY = bottom - flick.height
    }
    Rectangle { visible: root.headerLine; y: root.headerHeight - 1; width: parent.width; height: 1; color: root.c.divider }
    Rectangle { x: root.atRight ? 0 : parent.width - 1; width: 1; height: parent.height; color: root.c.divider }
}
