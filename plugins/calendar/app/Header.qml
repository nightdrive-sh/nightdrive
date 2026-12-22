import QtQuick
import qs
import qs.kit
import "Dates.js" as Dates

// The view's header. In the middle the month's, week's or day's name between the arrows that change it: < November 2026 >,
// and after them Today while another day is picked (its room is kept, so the arrows don't move when it comes). On the
// left the switch between Day, Week, Month and Agenda (the kit's AppSegments, its fill sliding to the one shown), on the
// right Search and New, New apart as the one that makes something (Jari 2.11.). A long name gives way to the buttons.
// While the search is open it has its own words and span, so the arrows and the name step aside.
// In a narrow window (#2025) the words don't fit: the buttons become their glyphs and the name its short form
// ("Nov 2026", "W45 · 2–8 Nov", "3 Nov 2026"), rather than the buttons running into each other and Month losing its last letter.
Item {
    id: root
    required property var app           // the window: day, today, view, searching, agendaDays, page(), pickDay(), setView(), newEvent(), openSearch()
    required property QtObject c

    readonly property date day: Dates.parse(app.day)
    // The day view's name is the day's own: "Tue 3 November 2026", short "3 Nov 2026" (its column says the weekday)
    function names(d, short) {
        const f = Dates.weekFirst(d, Regional.weekStart), l = Dates.addDays(f, 6)
        if (app.view === "month") return Regional.format(d, short ? "MMM yyyy" : "month")
        if (app.view === "day") return Regional.format(d, short ? "medium" : "long")
        if (app.view === "agenda") return Regional.range(d, Dates.addDays(d, app.agendaDays - 1), short)
        return short ? "W" + Dates.weekNumber(f) + " · " + Regional.range(f, l, true)
                     : "Week " + Dates.weekNumber(f) + "  ·  " + Regional.range(f, l)
    }
    readonly property string longName: names(day, false)
    readonly property string shortName: names(day, true)
    // Narrower still (a list of the week's days under three glyphs), a week is its days alone: "2 – 8 Nov"
    // the day its date without the year ("3.11.", its column says the rest) and the agenda its first day: "3.11. –"
    readonly property string tinyName: app.view === "week"
        ? Regional.range(Dates.weekFirst(day, Regional.weekStart), Dates.addDays(Dates.weekFirst(day, Regional.weekStart), 6), true)
        : app.view === "agenda" ? Regional.format(day, "day") + " –" : app.view === "day" ? Regional.format(day, "day") : shortName
    readonly property string unit: app.view === "agenda" ? "days" : app.view
    readonly property var views: ["day", "week", "month", "agenda"]
    readonly property int gap: tiny ? 6 : compact ? 10 : 16        // between the groups

    // The buttons are the kit's large ones, as Tasks' page top (#3977): 36 high, 14 px words; a narrow window has their
    // glyphs alone, as large (#5682: small ones sat beside Claude's large one there)
    // One pane as narrow as a phone: the switch and the arrows give up some room, or the name has none
    readonly property bool tiny: width < 530
    readonly property int iconSize: tiny ? 26 : 36     // the arrows' width
    readonly property int apart: tiny ? 2 : 8          // between the buttons at the right
    // What the words take, measured in the theme's font so a wider font turns to glyphs sooner. The buttons are the
    // kit's large ones: AppButton is its label + 30 (and a glyph, 15 + 8), AppHeaderButton 36, an AppSegments part its
    // label + 30 and 2 for the frame. The middle is centred, so it needs twice the wider side's room around it
    FontMetrics { id: words; font.family: root.c.font; font.pixelSize: Theme.size.text }
    FontMetrics { id: big; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold }
    readonly property real leftWide: 4 * 30 + words.advanceWidth("Day") + words.advanceWidth("Week") + words.advanceWidth("Month")
                                     + words.advanceWidth("Agenda") + 2
    readonly property real todayWide: 30 + words.advanceWidth("Today") + 8
    readonly property real newWide: 15 + 8 + 30 + words.advanceWidth("New") + 36 + 8      // and Search's glyph before it
    // The widest name the view can have, so the arrows stay put as the months go by: every month's name this year,
    // for a week every pair of months' with two-digit days, written the region's way (Regional.range), and for a day
    // each weekday in each month, two-digit days
    function widest(short) {
        let w = 0
        for (let i = 0; i < 12; i++) {
            const y = day.getFullYear()
            if (app.view === "month")
                w = Math.max(w, big.advanceWidth(Regional.format(new Date(y, i, 1), short ? "MMM yyyy" : "month")))
            else if (app.view === "day")
                for (let j = 0; j < 7; j++) w = Math.max(w, big.advanceWidth(names(new Date(y, i, 22 + j), short)))
            else if (app.view === "agenda")   // days over two months, two-digit days
                w = Math.max(w, big.advanceWidth(Regional.range(new Date(y, i, 28), new Date(y, i + 1, 26), short)))
            else   // a week over two months, two-digit days: the widest the name gets
                w = Math.max(w, big.advanceWidth((short ? "W00 · " : "Week 00  ·  ")
                                                 + Regional.range(new Date(y, i, 28), new Date(y, i + 1, 3), short)))
        }
        return w
    }
    readonly property bool compact: 2 * (Math.max(leftWide, todayWide + newWide) + 16) + 2 * (36 + 4) + 12 + widest(false) > width

    Row {
        id: left
        anchors.verticalCenter: parent.verticalCenter
        spacing: root.compact ? 4 : 8       // glyphs need less air than words
        AppSegments {
            c: root.c; compact: root.compact; large: !root.tiny
            options: [{ label: "Day", glyph: "calendar-clock", tip: "Day view", keys: "⇧D" },
                      { label: "Week", glyph: "columns-3", tip: "Week view", keys: "⇧W" },
                      { label: "Month", glyph: "calendar-days", tip: "Month view", keys: "⇧M" },
                      { label: "Agenda", glyph: "list", tip: "The days ahead as a list", keys: "⇧A" }]
            current: root.app.searching ? -1 : root.views.indexOf(root.app.view)
            onPicked: i => root.app.setView(root.views[i])
        }
    }

    // The name between its arrows, in the middle of the header; pushed aside by the left group when the room is short,
    // and the name elided before Today's room and New
    Row {
        id: middle
        anchors.verticalCenter: parent.verticalCenter
        readonly property real leftEdge: left.width > 0 ? left.width + root.gap : 0
        // Today's room is kept while it's away, so the arrows stay put; in a narrow window the name needs it more
        readonly property real rightEdge: searchButton.x - root.gap - (today.visible || !root.compact ? today.width + 8 : 0)
        visible: !root.app.searching
        readonly property real room: rightEdge - leftEdge
        x: Math.max(leftEdge, Math.min((root.width - width) / 2, rightEdge - width))
        spacing: 4
        AppHeaderButton { c: root.c; glyph: "chevron-left"; implicitWidth: root.iconSize
                        tip: "Previous " + root.unit; keys: "PgUp"; tipAlign: "left"; onClicked: root.app.page(-1) }
        Text {
            id: heading
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, Math.min(root.widest(root.compact) + leftPadding + rightPadding, middle.room - 2 * (root.iconSize + middle.spacing)))
            leftPadding: 6; rightPadding: 6
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            text: !root.compact ? root.longName
                : big.advanceWidth(root.shortName) + leftPadding + rightPadding <= width ? root.shortName : root.tinyName
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
        }
        AppHeaderButton { c: root.c; glyph: "chevron-right"; implicitWidth: root.iconSize
                        tip: "Next " + root.unit; keys: "PgDn"; tipAlign: "left"; onClicked: root.app.page(1) }
    }

    AppButton {
        id: today
        anchors.left: middle.right; anchors.leftMargin: 8; anchors.verticalCenter: parent.verticalCenter
        visible: root.app.day !== root.app.today && !root.app.searching
        c: root.c; large: true; glyph: root.compact ? "calendar-check" : ""; label: root.compact ? "" : "Today"; tip: "Go to today"; keys: "t"; tipAlign: "left"
        onClicked: root.app.pickDay(root.app.today)
    }
    AppHeaderButton {
        id: searchButton
        anchors.right: newButton.left; anchors.rightMargin: root.apart; anchors.verticalCenter: parent.verticalCenter
        c: root.c; glyph: "search"; tip: "Search events"; keys: "/  ⌘F"; tipAlign: "right"
        onClicked: root.app.openSearch("")
    }
    AppButton {
        id: newButton
        anchors.right: claudeButton.visible ? claudeButton.left : parent.right; anchors.rightMargin: claudeButton.visible ? root.apart : 0
        anchors.verticalCenter: parent.verticalCenter
        c: root.c; large: true; glyph: "plus"; label: root.compact ? "" : "New"; tip: "New event"; keys: "n  ⌘N"
        onClicked: root.app.newEvent(root.app.day)
    }
    // Claude (#5132), last in the window's top right corner as in every app that has it; in the pane's heading while
    // that shows
    ClaudeButton {
        id: claudeButton
        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        visible: root.app.claudeHere
        c: root.c
        tip: "Plan with Claude"
        asks: root.app.claudeAsks
        onClicked: root.app.showClaude(true)
    }
}
