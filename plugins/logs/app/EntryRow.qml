import QtQuick
import qs
import qs.kit

// One entry: its time, its level as a coloured word, the unit or signal it came from (in a list of several), and its message on one line. A
// stack trace is folded under it (a count of its lines at the right); open (⏎ or a click on the count) shows it whole in
// the monospace and the message wrapped. A rule.fired sits under the signal that fired it, its topic after a ↳. In a narrow
// list the time and the unit go on a line of their own over the message. A marked row (s, ⇧-click) has the kit's checked
// colour.
AppRow {
    id: row
    required property QtObject store
    required property int index
    required property int n
    required property string time
    required property string level
    required property string who
    required property string message
    required property string trace
    required property bool open
    required property bool child
    property bool narrow: false
    property int whoWidth: 170
    signal picked(int modifiers)        // a click, with the keys held: ⇧ marks a span, ⌘/Ctrl one row (#4433)
    signal toggled()
    signal menu(point pos)              // a right click, at the pointer in the row's coordinates

    readonly property int lines: trace ? trace.split("\n").length : 0
    readonly property color levelColor: level === "error" || level === "critical" ? c.danger
        : level === "warning" ? c.warning : level === "notice" ? c.primary : level === "debug" ? c.faint : c.dim
    readonly property string levelWord: ({ debug: "debug", info: "info", notice: "note", warning: "warn",
                                           error: "error", critical: "crit" })[level] || level
    width: ListView.view ? ListView.view.width : 0
    implicitHeight: body.implicitHeight + (narrow ? 14 : 10)
    selected: index === store.index
    checked: store.marks[n] === true

    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: row.picked(point.modifiers)
        onDoubleTapped: if (!(point.modifiers & (Qt.ShiftModifier | Qt.ControlModifier | Qt.MetaModifier))) row.toggled()
    }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: row.menu(point.position) }

    Item {
        id: body
        anchors.left: parent.left; anchors.leftMargin: row.c.rowPad
        anchors.right: parent.right; anchors.rightMargin: row.c.rowPad
        anchors.verticalCenter: parent.verticalCenter
        implicitHeight: (row.narrow ? meta.height + 3 : 0) + Math.max(msg.implicitHeight, timeText.implicitHeight)
                        + (row.open ? traceText.implicitHeight + 8 : 0)

        // Time, level and who: a column each in a wide list, a line over the message in a narrow one
        Row {
            id: meta
            y: row.narrow ? 0 : (msg.lineH - height) / 2
            spacing: 10
            Text {
                id: timeText
                width: row.narrow ? implicitWidth : 62
                text: row.time; color: row.checked ? row.c.dim : row.c.faint
                font.family: row.c.mono; font.pixelSize: Theme.size.small
            }
            Text {
                width: row.narrow ? implicitWidth : 38
                text: row.levelWord; color: row.levelColor
                font.family: row.c.mono; font.pixelSize: Theme.size.small
                font.weight: row.level === "error" || row.level === "critical" ? Theme.weight.demibold : Theme.weight.normal
            }
            Text {
                visible: row.whoWidth > 0
                width: row.narrow ? Math.min(implicitWidth, body.width - x) : row.whoWidth
                text: (row.child ? "↳ " : "") + row.who; color: row.c.dim; elide: Text.ElideRight; textFormat: Text.PlainText
                font.family: row.c.font; font.pixelSize: Theme.size.small
            }
        }

        // The message: one line, or all of it once open. Plain text: a log line may hold anything, HTML too
        Text {
            id: msg
            readonly property real lineH: fm.height
            x: row.narrow ? 0 : meta.width + 10
            y: row.narrow ? meta.height + 3 : 0
            width: body.width - x - (count.visible ? count.width + 10 : 0)
            text: row.message
            textFormat: Text.PlainText
            wrapMode: row.open ? Text.Wrap : Text.NoWrap
            maximumLineCount: row.open ? 40 : 1
            elide: Text.ElideRight
            color: row.level === "error" || row.level === "critical" || row.selected || row.checked ? row.c.title : row.c.text
            font.family: row.c.font; font.pixelSize: Theme.size.body
            FontMetrics { id: fm; font: msg.font }
        }
        // A folded trace: how many lines, a click opens it
        Text {
            id: count
            visible: row.lines > 0
            anchors.right: parent.right
            y: msg.y + (msg.lineH - height) / 2
            text: (row.open ? "▾ " : "▸ ") + row.lines + (row.lines === 1 ? " line" : " lines")
            color: hoverCount.hovered ? row.c.text : row.c.faint
            font.family: row.c.font; font.pixelSize: Theme.size.small
            HoverHandler { id: hoverCount; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: row.toggled() }
        }
        Text {
            id: traceText
            visible: row.open
            x: row.narrow ? 0 : msg.x
            y: msg.y + msg.height + 6
            width: body.width - x
            text: row.open ? row.trace : ""
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            color: row.c.dim
            font.family: row.c.mono; font.pixelSize: Theme.size.small
        }
    }
}
