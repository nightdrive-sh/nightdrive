import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// The user's electric car (#6016): searched in the list that comes with Maps (lib/cars.json, so nobody is told which it is), which
// fills in its numbers, each to be changed; one that isn't there is written by hand. ⏎ takes the row, then saves; Esc leaves it as it was.
AppPanel {
    id: root
    property bool choosing: false       // the list is looked through; else the numbers
    property int index: 0               // the row the keys are on
    property var from: null             // the car of the list the numbers were filled from
    property string wrong: ""
    property string plug: "ccs"
    readonly property var cars: visible ? JSON.parse(file.text()).cars : []
    readonly property var shown: visible && choosing ? Charge.find(cars, search.text) : []
    readonly property var plugWords: ({ ccs: "CCS", chademo: "CHAdeMO", type2: "Type 2 only" })
    // The numbers have been changed: a click beside the panel doesn't lose them
    readonly property string said: JSON.stringify([name.text, usable.text, use.text, dc.text, ac.text, plug, winter.text, cold.on, atStop.text, atEnd.text])
    property string opened: ""

    signal saved(var was)               // was: Prefs.carKept() before
    signal removed(var was)
    signal closed()

    visible: false
    cardWidth: Math.min(580, width - 24)
    spacing: 16
    onOutsideTapped: if (said === opened) cancel()

    function begin() {
        const car = Prefs.car
        from = null; wrong = ""
        winter.text = String(Prefs.carWinter); cold.on = Prefs.winter
        atStop.text = String(Prefs.carLeastStop); atEnd.text = String(Prefs.carLeastEnd)
        put(car || { name: "", usable: 0, use: 0, plug: "ccs", dc: 0, ac: 0 })
        visible = true
        if (car) edit(); else choose()
        opened = said
    }
    function cancel() { visible = false; closed() }
    // Esc: from the list back to the numbers there were, else out
    function back() { if (choosing && (Prefs.car || from || said !== opened)) edit(); else cancel() }
    function choose() { choosing = true; search.text = ""; index = 0; list.positionViewAtBeginning(); search.input.forceActiveFocus() }
    function edit() { choosing = false; const field = name.text ? use : name; field.input.forceActiveFocus(); field.input.selectAll() }
    function put(car) {
        const words = n => n ? String(n) : ""
        name.text = car.name; plug = car.plug
        usable.text = words(car.usable); use.text = words(car.use); dc.text = words(car.dc); ac.text = words(car.ac)
    }
    function take(i) {
        const car = shown[i]
        if (!car && i !== shown.length) return
        from = car || null
        wrong = ""
        put(car ? Charge.filled(car) : { name: search.text.trim(), usable: 0, use: 0, plug: "ccs", dc: 0, ac: 0 })
        edit()
    }
    function answer() {
        const numbers = [[usable, 1, 500, "Give the usable battery in kWh"], [use, 1, 200, "Give the consumption in kWh/100 km"], [dc, 0, 5000, "Give the DC power in kW, or leave it empty"],
                         [ac, 0, 5000, "Give the AC power in kW, or leave it empty"], [winter, 0, 200, "Give the winter's extra as 0 to 200 %"],
                         [atStop, 0, 50, "Give the least charge at a charger as 0 to 50 %"], [atEnd, 0, 90, "Give the least charge on arrival as 0 to 90 %"]]
        const read = numbers.map(n => !n[0].text.trim() && (n[0] === dc || n[0] === ac) ? 0 : Charge.number(n[0].text, n[1], n[2]))
        const bad = read.findIndex(isNaN)
        if (bad >= 0) { wrong = numbers[bad][3]; numbers[bad][0].input.forceActiveFocus(); return }
        const was = Prefs.carKept()
        Prefs.setCar({ name: name.text.trim() || "Your car", usable: read[0], use: read[1], plug: plug, dc: read[2], ac: read[3] })
        Prefs.setWinter(cold.on, Math.round(read[4]))
        Prefs.setLeast(Math.round(read[5]), Math.round(read[6]))
        cancel()
        saved(was)
    }
    function remove() {
        const was = Prefs.carKept()
        Prefs.setCar(null)
        cancel()
        removed(was)
    }
    FileView { id: file; path: Quickshell.shellDir + "/../lib/cars.json"; blockLoading: true }

    component Words: Text { width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small }
    component Field: AppField {
        c: root.c
        width: (parent.width - parent.spacing) / 2
        input.maximumLength: 7
        input.inputMethodHints: Qt.ImhFormattedNumbersOnly
        onAccepted: root.answer()
        onEscaped: root.cancel()
    }

    Text { textFormat: Text.PlainText; text: "Your car"; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold; color: root.c.title }

    // The list
    AppField {
        id: search
        visible: root.choosing
        width: parent.width
        c: root.c; label: "Make and model"
        onTextChanged: { root.index = 0; list.positionViewAtBeginning() }
        onAccepted: root.take(root.index)
        onEscaped: root.back()
        keyFilter: e => {
            const d = e.key === Qt.Key_Down ? 1 : e.key === Qt.Key_Up ? -1 : e.key === Qt.Key_PageDown ? 5 : e.key === Qt.Key_PageUp ? -5 : 0
            if (!d) return
            root.index = Math.max(0, Math.min(root.shown.length, root.index + d))
            list.positionViewAtIndex(root.index, ListView.Contain)
            e.accepted = true
        }
    }
    ListView {
        id: list
        visible: root.choosing
        width: parent.width
        height: Math.max(144, Math.min(336, root.height - 300))
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        // The last is for a car that isn't among them
        model: root.shown.length + 1
        TouchScroll { view: list }
        delegate: AppNavRow {
            id: row
            required property int index
            readonly property var car: root.shown[index] || null
            width: list.width
            implicitHeight: 48
            c: root.c
            glyph: car ? "car" : "pencil"
            glyphMiddle: title.y + title.height / 2
            selected: root.index === index
            active: true
            onClicked: root.take(index)
            component Line: Text { x: 40; width: row.width - 50; elide: Text.ElideRight; textFormat: Text.PlainText; font.family: root.c.font; font.features: { "tnum": 1 } }
            Line {
                id: title
                y: 6
                text: row.car ? Charge.name(row.car) : root.shown.length ? "Another car" : "Not in the list"
                color: row.selected ? root.c.title : root.c.text; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            }
            Line {
                y: 26
                text: row.car ? Charge.years(row.car) + "  ·  " + row.car.usable + " kWh usable  ·  WLTP " + M.distance(row.car.range * 1000, Prefs.imperial) : "Write its numbers yourself"
                color: root.c.dim; font.pixelSize: Theme.size.small
            }
        }
    }

    // The numbers
    AppField {
        id: name
        visible: !root.choosing
        width: parent.width
        c: root.c; label: "Name"
        input.maximumLength: 80
        onAccepted: root.answer()
        onEscaped: root.cancel()
    }
    Row {
        visible: !root.choosing
        width: parent.width
        spacing: 14
        Field { id: usable; label: "Usable battery"; hint: "kWh" }
        Field { id: use; label: "Consumption"; hint: "kWh/100 km" }
    }
    Words {
        visible: !root.choosing
        text: (root.from ? "Filled in from WLTP's range of " + M.distance(root.from.range * 1000, Prefs.imperial) + (root.from.gross ? " and what can be used of the " + root.from.gross + " kWh battery" : "")
            + ". " + (root.from.wltp ? "WLTP's own " + root.from.wltp + " kWh/100 km counts charging losses too. " : "")
            + (root.from.unsure ? "The battery's source doesn't say whether that much can be used of it. " : "") : "") + "Your car's own average on the road is a better figure, if you know it."
    }
    Row {
        visible: !root.choosing
        width: parent.width
        spacing: 14
        Field { id: dc; label: "Fast charging, DC"; hint: "kW at most" }
        Field { id: ac; label: "Charging, AC"; hint: "kW at most" }
    }
    Column {
        visible: !root.choosing
        width: parent.width
        spacing: 6
        Text { textFormat: Text.PlainText; text: "Fast charging plug"; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body }
        AppSegments {
            c: root.c
            options: Prefs.carPlugs.map(p => ({ label: root.plugWords[p] }))
            current: Prefs.carPlugs.indexOf(root.plug)
            onPicked: i => root.plug = Prefs.carPlugs[i]
        }
    }
    Row {
        visible: !root.choosing
        width: parent.width
        spacing: 14
        Field { id: winter; label: "Extra in winter"; hint: "% more consumption" }
        AppCheck { id: cold; anchors.bottom: parent.bottom; anchors.bottomMargin: 5; c: root.c; label: "Add it now"; onAccepted: root.answer() }
    }
    Row {
        visible: !root.choosing
        width: parent.width
        spacing: 14
        Field { id: atStop; label: "Least charge at a charger"; hint: "%" }
        Field { id: atEnd; label: "Least charge on arrival"; hint: "%" }
    }
    Words { visible: !root.choosing && root.wrong !== ""; text: root.wrong; color: root.c.danger }

    Item {
        width: parent.width
        height: answers.height
        AppButton {
            visible: !root.choosing && Prefs.car !== null
            c: root.c; large: true; quiet: true; panelAnswer: true
            glyph: "trash-2"; label: "Remove"; tip: compact ? "Remove your car" : ""; tipAlign: "left"
            compact: fullWidth + answers.width + 8 > parent.width
            onClicked: root.remove()
        }
        Row {
            id: answers
            x: parent.width - width
            spacing: 8
            AppButton {
                visible: !root.choosing
                c: root.c; large: true; panelAnswer: true
                glyph: "search"; label: "Choose another"; compact: root.width < 600; tip: compact ? "Choose another car" : ""
                onClicked: root.choose()
            }
            AppButton {
                visible: !root.choosing
                c: root.c; large: true; strong: true; panelAnswer: true
                glyph: "check"; label: "Save"; cap: "⏎"
                onClicked: root.answer()
            }
            AppButton {
                c: root.c; large: true; panelAnswer: true
                glyph: "x"; label: "Cancel"; cap: "Esc"
                onClicked: root.choosing ? root.back() : root.cancel()
            }
        }
    }
}
