import QtQuick
import qs
import qs.kit
import "ActionRows.js" as Rows
import "kit/FilePath.js" as FilePath

// What an action's last run printed (#5050): how it went, its output, and Copy, Run again and Open as file. Opened by
// itself as one ends whose output is what it was run for, else from the Actions menu, the toast's Show and the
// notification's Open (ActionsMenu). While one runs the output is followed as it comes.
AppPanel {
    id: root
    required property var actions       // Actions: starting
    required property var toast
    property string actionId: ""
    property real since: 0              // when it opened: r waits a moment, as a key meant for the list may come then
    property var row: null              // `tasks action --json --log ID`: the action, output, cut
    readonly property bool going: !!actions.starting[actionId] || !!(row && row.running)
    signal closed()
    signal again(var action)
    visible: false
    cardWidth: 860                      // some 100 characters of the monospace: a table's lines stay whole
    spacing: 14
    padX: width < 480 ? 16 : 28
    padY: height < 480 ? 16 : 24

    // It shows once it is read, so it never shows the last one's; may() then: whether it still should
    property var may: null
    function open(id, ok) {
        may = ok
        if (visible && id === actionId) { read(); return }
        if (!visible) row = null
        actionId = id
        read()
    }
    function close() { if (!visible) return; visible = false; may = null; AppSelection.clear(); closed() }

    property bool reading: false
    property bool more: false           // asked for while one is on its way
    function read() {
        if (reading) { more = true; return }
        reading = true
        const id = actionId
        cli.run(["action", "--json", "--log=" + id], (d, err) => {
            reading = false
            const next = more || id !== actionId
            more = false
            if (next) Qt.callLater(read)
            if (id !== actionId) return
            if (!d) { toast.show(err, { danger: true }); may = null; return }
            put(d)
        })
    }
    function put(d) {
        const first = !visible, end = flick.atYEnd, ran = !!(row && row.running), good = !d.running && !!d.last && d.last.ok
        if (first) {
            if (!may || !may()) { may = null; return }
            row = d
            visible = true
            since = Date.now()
            forceActiveFocus()
            if (toast.text === d.name + " started") toast.hide()    // it has ended, or goes on here
        } else row = d
        may = null
        // One that runs is followed at its end, and a failure says why there; a result is read from its beginning
        if (!first && !(ran && end)) return
        stick = !(good && (first || d.show_result))
        if (stick) toEnd()
        else flick.contentY = 0
    }
    property bool stick: false          // at the end, where it stays as the text is laid out, till the user moves
    function toEnd() { flick.contentY = Math.max(0, flick.contentHeight - flick.height) }
    function scroll(d) { stick = false; flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + d)) }
    // Not while the window is hidden (closed, #3967), as Actions' reads: shown again, it reads at once
    readonly property bool inSight: visible && actions.app.visible
    onInSightChanged: if (inSight) read()
    Timer { interval: 1000; repeat: true; running: root.inSight && root.going; onTriggered: root.read() }
    // Started again: at once the new run's, not the last one's output
    Connections {
        target: root.actions
        function onStartingChanged() { if (root.visible) root.read() }
    }
    Cli { id: cli }                     // its own: not behind the menu's reads
    ClipCopy { id: clip }

    function when(stamp) {
        const d = new Date(stamp), time = Regional.time(Qt.formatTime(d, "HH:mm")), day = Regional.relative(d)
        return day === time ? time : day + " " + time
    }
    function copy() { clip.copy(row.output); toast.show("Copied") }

    onOutsideTapped: close()
    Keys.onPressed: e => {
        const page = flick.height - 40, ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape) close()
        else if (AppSelection.isCopy(e) || e.key === Qt.Key_C) { if (!AppSelection.copy() && row && row.output) copy() }
        else if (e.key === Qt.Key_R && !ctrl) { if (!e.isAutoRepeat && !going && row && Date.now() - since > 700) again(row) }
        else if (e.key === Qt.Key_Down || e.key === Qt.Key_J) scroll(48)
        else if (e.key === Qt.Key_Up || e.key === Qt.Key_K) scroll(-48)
        else if (e.key === Qt.Key_PageDown || e.key === Qt.Key_Space) scroll(page)
        else if (e.key === Qt.Key_PageUp) scroll(-page)
        else if (e.key === Qt.Key_Home) scroll(-flick.contentHeight)
        else if (e.key === Qt.Key_End) toEnd()
        else return
        e.accepted = true
    }

    Column {
        id: head
        width: parent.width
        spacing: 4
        Text {
            width: parent.width
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: root.row ? root.row.name : ""
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        }
        Text {
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            readonly property bool bad: !root.going && !!root.row && !!root.row.last && root.row.last.ok === false
            text: !root.row ? "" : [root.row.project || root.row.repo || "",
                                    root.going && !root.row.running ? "Starting…" : Rows.went(root.row, root.when)].filter(x => x).join(" · ")
            color: bad ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
    }
    Rectangle {
        width: parent.width
        // As tall as what it holds, up to what the window leaves it: then it scrolls inside, under its heading
        readonly property real room: root.height - 2 * root.margin - 2 * root.padY - head.height - answers.height - 2 * root.spacing
        height: Math.min(flick.contentHeight + 24, Math.max(96, room))
        radius: 8
        color: root.c.codeBlock
        Flickable {
            id: flick
            TouchScroll { view: flick; onScrolled: root.stick = false }
            onMovementStarted: root.stick = false
            onContentHeightChanged: if (root.stick) root.toEnd()
            onHeightChanged: if (root.stick) root.toEnd()
            anchors.fill: parent; anchors.margins: 12
            contentWidth: width
            contentHeight: body.height
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: body
                width: flick.width
                spacing: 8
                Text {
                    readonly property bool empty: !root.row || root.row.output === ""
                    visible: empty || root.row.cut
                    width: parent.width
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    text: !empty ? "Only its end is here: the file has it all." : root.going ? "Nothing printed yet." : "It printed nothing."
                    color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
                }
                // Plain text, not the kit's AppText, whose rich text takes a second to lay out a build's whole log
                TextEdit {
                    id: said
                    visible: text !== ""
                    width: parent.width
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                    text: root.row ? root.row.output : ""
                    readOnly: true
                    selectByMouse: true
                    activeFocusOnPress: false
                    persistentSelection: true
                    color: root.c.body; font.family: root.c.mono; font.pixelSize: Theme.size.body
                    selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
                    onSelectedTextChanged: AppSelection.took(said)
                    HoverHandler { cursorShape: Qt.IBeamCursor }
                }
            }
        }
        Rectangle {
            visible: flick.contentHeight > flick.height + 1
            x: parent.width - 6; width: 3; radius: 1.5
            y: 12 + flick.visibleArea.yPosition * flick.height
            height: Math.max(16, flick.visibleArea.heightRatio * flick.height)
            color: root.c.line
        }
    }
    Flow {
        id: answers
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; panelAnswer: true; visible: !!root.row && root.row.output !== ""; glyph: "copy"; label: "Copy"; cap: "c"; onClicked: root.copy() }
        AppButton { c: root.c; large: true; panelAnswer: true; busy: root.going; glyph: root.going ? "loader-circle" : "rotate-cw"; label: root.going ? "Running" : "Run again"; cap: root.going ? "" : "r"; onClicked: if (!root.going) root.again(root.row) }
        AppButton { c: root.c; large: true; panelAnswer: true; glyph: "file-text"; label: "Open as file"; onClicked: Qt.openUrlExternally(FilePath.url(root.row.log)) }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Close"; cap: "Esc"; onClicked: root.close() }
    }
}
