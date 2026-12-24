import QtQuick
import qs

// A page's top, as Tasks has it (#3885): its name big (c.titleSize), a glyph in its own colour before it when it has one,
// a line under it (how many, where: subtitle), and buttons at the right, level with the name (the default content: a
// New, a ⋯: AppButton large, AppHeaderButton, ClaudeButton last), which it centres on the name's line. The name's capitals start where a 17 px wordmark's at
// c.top would, a few px under the sidebar's logo (AppLook.logoTop), whatever the font. Put it at the page's top (x 0, the page's width); a list goes
// under it (its height ends at the subtitle).
Item {
    id: root
    required property QtObject c
    property string title
    property string subtitle
    property string glyph: ""                   // e.g. a project's icon
    property color glyphColor: c.dim
    property real indent: c.pad + 16            // the name's and the buttons' distance from the edges
    property int titleSize: c.titleSize         // the name's size: a page about one thing among many (Chat's channel) a step smaller
    property bool clickableSubtitle: false      // a click on the subtitle (Tasks: a project's folder) gives subtitleClicked
    property bool clickableTitle: false         // a click on the name (Chat: a channel's details) gives titleClicked
    // The subtitle ends before the buttons, on one line cut at its end (Chat's topic: it ran under them, Jari #5182),
    // a little further under the name; false: as wide as the page, cut in its middle (a folder)
    property bool subtitleShort: false
    // false: without a subtitle the header ends at the name and the page moves up (Reader, whose line shows only when it
    // has something to say, #5669); true: the line's room stays, so the page doesn't move as the subtitle comes and goes
    property bool subtitleRoom: true
    // false: the name and subtitle make way for something in their place (a search field), which lines up with nameItem
    property bool titleShown: true
    readonly property Item nameItem: heading
    // The way back on a page inside another (Settings' Background, Forge's print): an arrow before the name, its glyph
    // where the name would start, and the name makes room for it (#5901). backClicked goes back.
    property bool back: false
    property string backTip: "Back"
    property string backKeys: "Esc"
    property bool backPicked: false             // lit, as a drop's target (Forge: out of the group)
    readonly property alias backItem: backButton
    signal backClicked()
    default property alias actions: actionRow.data
    signal subtitleClicked()
    signal titleClicked()
    // The name and the line under it this much higher than level with the sidebar's name, what follows the header
    // staying where it was (Tasks: 4, beside its bigger logo, #3977)
    property int lift: 0
    implicitHeight: (subtitle || subtitleRoom ? sub.y + sub.height : heading.y + heading.height) + lift

    // The wordmark's capitals' top at 17 px, measured: the line this name's capitals start on (the logo has grown since, #3977)
    FontMetrics { id: sideName; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    FontMetrics { id: headName; font: heading.font }
    readonly property real sideCapTop: sideName.ascent + sideName.tightBoundingRect("T").y
    readonly property real headCapTop: headName.ascent + headName.tightBoundingRect("T").y

    AppHeaderButton {
        id: backButton
        visible: root.back
        x: root.indent - (width - glyphSize) / 2
        anchors.verticalCenter: heading.verticalCenter
        c: root.c; glyph: "arrow-left"; hitSize: 44; picked: root.backPicked
        tip: root.backTip; keys: root.backKeys
        onClicked: root.backClicked()
    }
    Text {
        id: icon
        textFormat: Text.PlainText
        visible: root.titleShown && root.glyph !== ""
        x: heading.start
        anchors.verticalCenter: heading.verticalCenter
        text: Icons.g(root.glyph || "folder")
        font.family: Icons.familyLight; font.pixelSize: Math.round(root.titleSize * 0.95)   // the capitals' size
        color: root.glyphColor
    }
    Text {
        id: heading
        readonly property real start: root.indent + (root.back ? 44 : 0)
        x: start + (icon.visible ? icon.width + 12 : 0)
        y: root.c.top + root.sideCapTop - root.headCapTop - root.lift
        visible: root.titleShown
        width: Math.min(implicitWidth, Math.max(0, actionRow.x - 16 - x))
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: root.title
        font.family: root.c.font
        font.pixelSize: root.titleSize
        font.weight: Theme.weight.demibold
        font.letterSpacing: -0.4
        color: root.c.title
        TapHandler { enabled: root.clickableTitle; onTapped: root.titleClicked() }
        HoverHandler { enabled: root.clickableTitle; cursorShape: Qt.PointingHandCursor }
    }
    Text {
        id: sub
        anchors.left: heading.left
        anchors.top: heading.bottom; anchors.topMargin: root.subtitleShort ? 9 : 6
        visible: root.titleShown
        // A long one (a folder) is cut in its middle, so its start and its own name stay in sight
        width: Math.min(implicitWidth, (root.subtitleShort ? actionRow.x - 24 : root.width - root.indent) - x)
        elide: root.subtitleShort ? Text.ElideRight : Text.ElideMiddle
        textFormat: Text.PlainText
        text: root.subtitle
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.c.dim
        TapHandler { enabled: root.clickableSubtitle; onTapped: root.subtitleClicked() }
        HoverHandler { enabled: root.clickableSubtitle; cursorShape: Qt.PointingHandCursor }
    }
    Row {
        id: actionRow
        anchors.right: parent.right; anchors.rightMargin: root.indent
        anchors.verticalCenter: heading.verticalCenter
        spacing: bareGlyphs ? 2 : 6         // pills need the air, glyphs have it around them
        // Bare glyphs and no pill among those shown: ClaudeButton is a bare glyph too
        readonly property bool bareGlyphs: {
            const shown = children.filter(k => k.visible && k.robot !== true)
            return shown.some(k => k.headerGlyph === true) && !shown.some(k => k.pill === true)
        }
        // A Row lines its children up at the top, so one of another height sat off the line (Diary's Claude button,
        // #5682): each is centred here, and no app has to remember it
        onChildrenChanged: { for (const k of children) k.anchors.verticalCenter = verticalCenter }
    }
}
