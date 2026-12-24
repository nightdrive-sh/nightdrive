import QtQuick
import qs
import qs.kit
import "kit/Markdown.js" as Markdown
import "kit/LineHeight.js" as LineHeight

// The open message, laid out as Notes' note: its bar at the top (MessageBar), then, scrolling together, its header
// (title, sender, when, the sender's session and task), its buttons, its text as formatted Markdown (the kit's Markdown.js,
// which shows HTML in it as the text it is and loads nothing from the web), and its files, pictures large
// and sounds to play (Attachments). A link opens in the browser, its address shown at the foot while hovered. The keys are shell.qml's.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    property bool onePane: false
    property int barHeight: 54
    property int barTop: 12              // the bar's buttons' top, level with the sidebar's logo (#3977)
    // The list's first row's top: the title's capitals start 11 px under it, where Tasks' task page has its title (Jari, #3977)
    property real firstRow: 76
    readonly property int titleDrop: 11
    FontMetrics { id: headFont; font.family: root.c.font; font.pixelSize: root.c.titleSize; font.weight: Theme.weight.demibold }
    readonly property real capTop: headFont.ascent + headFont.tightBoundingRect("T").y
    signal back()
    signal archive()
    signal toggleRead()
    signal remove()
    signal press(string which)                 // a button, or the sender's "session" / "task"
    signal ask(int index)                      // a run button: RunPanel first; try and land: TaskButtons
    readonly property Item buttons: buttons    // where Try's menu of several opens
    signal viewImage(var images, int index)
    signal notice(string text, bool danger)
    readonly property QtObject sounds: files.sounds    // its sound files' player, for p and ← → (shell.qml)
    readonly property var message: store.message
    readonly property alias page: flick        // what scrolls, for the window's place (InboxKeep)
    readonly property int margin: width < 520 ? 22 : 40
    function scroll(d) { flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + d)) }
    function home() { flick.contentY = 0 }
    onMessageChanged: if (!message || message.id !== shownId) { shownId = message ? message.id : ""; home() }
    property string shownId: ""

    MessageBar {
        id: bar
        z: 2                                   // its tips over the message under it
        width: parent.width
        height: root.barHeight
        buttonsTop: root.barTop
        c: root.c
        onePane: root.onePane
        message: root.message
        margin: root.margin
        onBack: root.back()
        onArchive: root.archive()
        onToggleRead: root.toggleRead()
        onRemove: root.remove()
    }
    // Several selected: how many and what can be done to them, in the message's place
    SelectedPane {
        anchors.horizontalCenter: parent.horizontalCenter
        y: bar.height + Math.max(0, (parent.height - bar.height - height) / 2)
        c: root.c
        store: root.store
        onArchive: root.archive()
        onToggleRead: root.toggleRead()
        onRemove: root.remove()
    }

    Flickable {
        id: flick
        visible: !root.store.selection.any
        TouchScroll { view: flick }
        anchors.top: bar.bottom; anchors.bottom: parent.bottom
        width: parent.width
        clip: true
        contentHeight: page.y + page.implicitHeight + 40
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: page
            visible: !!root.message
            x: root.margin; y: Math.max(8, Math.round(root.firstRow + root.titleDrop - bar.height - root.capTop))
            width: Math.min(root.width - 2 * root.margin, 900)
            spacing: 22
            // Each part over the ones after it: a tip (the Session and task buttons', a command's card) reaches down
            // over what follows in the column, which would otherwise be drawn on top of it
            MessageHeader {
                z: 4
                width: parent.width
                c: root.c
                message: root.message
                onPress: which => root.press(which)
            }
            ActionButtons {
                id: buttons
                visible: actions.length > 0
                width: parent.width
                c: root.c
                actions: root.message ? root.message.actions || [] : []
                elsewhere: root.message ? root.message.elsewhere || "" : ""
                onPress: i => root.press(String(i))
                onAsk: i => root.ask(i)
            }
            Text {
                id: body
                visible: text !== ""
                width: Math.min(parent.width, 760)
                wrapMode: Text.Wrap
                textFormat: Text.RichText
                // Lines as roomy as Notes' reading view and Mail's message (LineHeight.READ, #4344)
                text: root.message && root.message.body ? LineHeight.whole(Markdown.html(root.message.body, root.c), LineHeight.READ) : ""
                font.family: root.c.font; font.pixelSize: Theme.size.text     // long text to read, as a message in Mail (#4145)
                color: root.c.body
                // Only addresses on the web: a box or a #tag (Notes' own links) does nothing here
                onLinkActivated: link => { if (/^(https?:\/\/|mailto:)/i.test(link)) Qt.openUrlExternally(link) }
                HoverHandler { cursorShape: body.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
            }
            Attachments {
                id: files
                visible: files.files.length > 0
                width: parent.width
                c: root.c
                files: root.message ? root.message.attachments || [] : []
                onView: i => root.viewImage(files.images, i)
                onNotice: (text, danger) => root.notice(text, danger)
            }
        }
    }

    // The address a hovered link goes to, as Notes shows it: a link's text can name another address than its own
    Rectangle {
        visible: /^(https?:\/\/|mailto:)/i.test(body.hoveredLink)
        anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 8
        width: Math.min(linkText.implicitWidth + 20, parent.width - 16); height: linkText.implicitHeight + 10
        radius: 6; color: root.c.solid; border.width: 1; border.color: root.c.divider
        Text {
            id: linkText
            anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
            verticalAlignment: Text.AlignVCenter; elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: body.hoveredLink
            font.family: root.c.font; font.pixelSize: Theme.size.caption; color: root.c.dim
        }
    }

    AppEmpty {
        visible: root.store.loaded && !root.message && !root.store.picked
        anchors.centerIn: parent
        room: parent.width - 48
        c: root.c
        size: 13
        text: root.store.messages.length ? "Pick a message to read it."
            : "Claude's sessions leave messages here when they have something for you to look at: tell one \"leave the results in my Inbox\"."
    }
}
