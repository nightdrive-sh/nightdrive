import QtQuick
import qs
import qs.kit
import "Dates.js" as Dates
import "Form.js" as Form
import "Repeat.js" as Repeat
import "links.js" as Links

// An event, opened from a view: its title, when, where, its calendar and notes, with Edit (e), which opens it in the
// editor, and Delete (d, Del, ⌫), which asks first (EventDelete). A recurring one (#2009) says its repeat, and which of
// its times Edit and Delete are for: this one or every one, the kit's segments (← →); one in a read-only calendar says
// why there are no buttons instead, as a note. Esc, Enter or a click outside close it. The place and notes show their web links
// clickable and short (links.js, #3444): a click opens one in the browser. An event with a meeting link (Teams, Meet,
// Zoom, Webex: lib/meeting.py, in the event as `meeting`) has Join (j), which opens the call, read only or not.
AppPanel {
    id: root
    required property var app           // the window: its calendars, to tell a read-only one
    property var event: null
    readonly property bool readOnly: {
        if (!event) return false
        const cal = app.calendars.find(x => x.id === event.calendar)
        return !cal || cal.read_only
    }
    // No Edit or Delete here: change.py and write.py refuse the same ones
    readonly property bool fixed: !!event && readOnly
    // This time or every time: only when the series is in the file (repeat); one time alone is just that
    readonly property bool asks: !!event && event.recurring && !!event.repeat && !fixed
    property string which: "this"       // a recurring event's: "this" time or "all"
    signal closed()
    signal editRequested(var event, string scope)
    signal deleteRequested(var event, string scope)
    cardWidth: Math.min(520, width - 24)     // a narrow window (#2025): the card fits in it
    spacing: 14

    function show(e) { event = e; which = "this"; shown = true; forceActiveFocus() }
    function close() { shown = false; closed() }
    // Shown as the app asked, not Item.visible, which goes false as a reload takes the old window down (CalendarKeep)
    property bool shown: false
    visible: shown
    function scope() { return !event || !event.recurring ? "" : asks ? which : "this" }
    function edit() { if (event && !fixed) { const e = event, s = scope(); close(); editRequested(e, s) } }
    // Only a web address opens: an event can come from anyone, and file: or an app's own scheme would open something
    // on this computer at their word
    function openLink(link) {
        if (/^https?:\/\//i.test(link.trim())) Qt.openUrlExternally(link.trim())
    }
    function join() { if (event && event.meeting) openLink(event.meeting.url) }
    function remove() { if (event && !fixed) { const e = event, s = scope(); close(); deleteRequested(e, s) } }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape || e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) close()
        else if (e.key === Qt.Key_E) edit()
        // Not ⌘J, Claude's (#5132)
        else if (e.key === Qt.Key_J && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) join()
        else if (e.key === Qt.Key_D || e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace) remove()
        else if (asks && (e.key === Qt.Key_Left || e.key === Qt.Key_H)) which = "this"
        else if (asks && (e.key === Qt.Key_Right || e.key === Qt.Key_L)) which = "all"
        e.accepted = true
    }

    // Plain text throughout: an event can come from anyone (an invitation, a shared calendar)
    Text {
        textFormat: Text.PlainText
        width: parent.width; wrapMode: Text.Wrap
        text: root.event ? root.event.title : ""
        color: c.title; font.family: c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
    }
    Text {
        textFormat: Text.PlainText
        width: parent.width; wrapMode: Text.Wrap
        text: root.event ? Dates.span(root.event, Regional) : ""
        color: c.text; font.family: c.font; font.pixelSize: Theme.size.body
    }
    // Its repeat (#2009): "Every week, until 1.6.2027"
    Text {
        textFormat: Text.PlainText
        visible: !!(root.event && root.event.recurring)
        width: parent.width; wrapMode: Text.Wrap
        text: root.event ? Repeat.text(root.event.repeat, Regional) : ""
        color: c.text; font.family: c.font; font.pixelSize: Theme.size.body
    }
    // Its reminder (#2006), when it has one: what the notification will say, and when
    Text {
        readonly property string said: root.event ? Form.reminderText(root.event, Regional.time("09:00")) : ""
        textFormat: Text.PlainText
        visible: said !== ""
        width: parent.width; wrapMode: Text.Wrap
        text: "Reminder " + said
        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.body
    }
    // The place and the notes: RichText (StyledText ignores the links' colour) of escaped text and links.js's <a> only,
    // so nothing the sender wrote is markup
    Text {
        textFormat: Text.RichText
        linkColor: c.accent      // a Text's links take this, not the <a>'s own style
        visible: !!(root.event && root.event.location)
        width: parent.width; wrapMode: Text.Wrap
        text: root.event ? Links.rich(root.event.location, c.accent, c.faint) : ""
        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.body
        onLinkActivated: link => root.openLink(link)
        HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
    }
    Row {
        spacing: 8
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 8; height: 8; radius: 4
            color: root.event ? root.event.color : "transparent"
        }
        Text {
            textFormat: Text.PlainText
            text: root.event ? root.event.calendar_name : ""
            color: c.dim; font.family: c.font; font.pixelSize: Theme.size.body
        }
    }
    // An invitation's notes run to 20 lines and more (Teams'): the card scrolls, so they show whole
    Text {
        textFormat: Text.RichText
        linkColor: c.accent      // a Text's links take this, not the <a>'s own style
        visible: !!(root.event && root.event.notes)
        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2
        text: root.event ? Links.rich(root.event.notes, c.accent, c.faint) : ""
        color: c.body; font.family: c.font; font.pixelSize: Theme.size.body
        onLinkActivated: link => root.openLink(link)
        HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
    }
    // Why there is no Edit or Delete: a note in the quiet colour, as it is no failure
    AppNote {
        visible: root.readOnly
        width: parent.width
        c: root.c
        tone: root.c.dim
        glyph: "lock"
        closable: false
        text: "Its calendar is read only here."
    }
    // Which times Edit and Delete are for (#2009): the kit's segments; the panel's keys (← → h l) move them
    AppSegments {
        visible: root.asks
        c: root.c
        large: true
        options: [{ label: "This time", keys: "←" }, { label: "Every time", keys: "→" }]
        current: root.which === "all" ? 1 : 0
        onPicked: i => root.which = i === 1 ? "all" : "this"
    }
    // The answers as PrintPanel's (#4927): the kit's large pills with their keys as caps, Join first (the one it leads
    // to) when there is a call. A Flow, so in a narrow card they go on two lines rather than out of it
    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            c: root.c; large: true; strong: true; panelAnswer: true
            visible: !!(root.event && root.event.meeting)
            glyph: "video"; label: root.event && root.event.meeting ? "Join " + root.event.meeting.service : ""; cap: "J"
            onClicked: root.join()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true; visible: !root.fixed
            glyph: "pencil"; label: "Edit"; cap: "E"
            onClicked: root.edit()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true; visible: !root.fixed
            glyph: "trash-2"; label: "Delete"; cap: "Del"
            onClicked: root.remove()
        }
        AppButton {
            c: root.c; large: true; panelAnswer: true
            glyph: "x"; label: "Close"; cap: "Esc"
            onClicked: root.close()
        }
    }
}
