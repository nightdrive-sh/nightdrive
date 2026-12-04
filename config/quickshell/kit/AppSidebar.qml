import QtQuick
import QtQuick.Layouts

// The sidebar on the window's left: the app's name (AppTitle) centred in the header's height, what it holds (AppNavRow
// rows and AppNavSection headings, typically) in a column from contentTop down, on a ground a step up from the window's
// (Tasks', #3885). Put it first in the window's RowLayout and give it a Layout.preferredWidth. The title's line takes a
// few small things at its right (titleItems: a spinner, a badge, a button that shows only while the pointer is on the
// line, titleHovered); AppAccountBar goes at the foot. A line on its right; without a title it is a second pane beside the
// first (Notes' list), with no ground of its own.
Rectangle {
    id: root
    required property QtObject c
    property string title
    property int titleSize: 17          // the logo's (AppTitle.pixelSize): Tasks' is bigger (#3977)
    property int headerHeight: 62       // as high as the view's header beside it, so the two titles line up
    property int contentTop: headerHeight + 13
    property int bottomMargin: 18
    // The name's top: centred in the header, or where the app puts it (Tasks: level with its page's heading)
    property real titleY: (headerHeight - titleText.height) / 2
    readonly property real titleBottom: titleY + titleText.height
    property bool raised: title !== ""
    // A line under the header, level with the one under the view's header beside it: for a sidebar whose header line holds
    // a search (Notes' list), so the line runs on across the window under it
    property bool headerLine: false
    property alias spacing: column.spacing
    default property alias content: column.data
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
    AppTitle { id: titleText; visible: root.title !== ""; x: root.c.compact ? 24 : 28; y: root.titleY; c: root.c; text: root.title; pixelSize: root.titleSize }
    // Over the title, the line's full width so the hover covers it all; above the column (z), so a card one of the
    // items opens under it (Mail's "Not sent") lies over the rows
    Item {
        width: parent.width; height: root.headerHeight
        z: 2
        HoverHandler { id: titleHover }
        Row {
            id: titleRow
            anchors.right: parent.right; anchors.rightMargin: root.titleRightMargin
            y: root.title !== "" ? root.titleY + (titleText.height - height) / 2 : (parent.height - height) / 2
            spacing: 2
        }
    }
    ColumnLayout {
        id: column
        anchors.fill: parent
        anchors.rightMargin: 1      // left of the line
        anchors.topMargin: root.contentTop
        anchors.bottomMargin: root.bottomMargin
        spacing: 2
    }
    Rectangle { visible: root.headerLine; y: root.headerHeight - 1; width: parent.width; height: 1; color: root.c.divider }
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: root.c.divider }
}
