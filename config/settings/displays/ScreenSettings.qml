import QtQuick
import qs
import qs.kit

// The picked screen's panel, beside the picture (below it in a narrow window): what it is and where (main, lid closed,
// away), Make main or Put away / Bring back, then its own settings as the launcher's Settings › Display has them:
// resolution, scale (the size it looks like) and refresh rate, each a list with the one in use checked. A virtual screen's
// size is VNC Display's, and a screen that is off has nothing to set until it is on: a line says so instead.
Item {
    id: root
    required property QtObject c
    required property DisplayCtl ctl
    property var screen: null
    signal makeMain()
    signal toggleAway()

    readonly property var info: screen ? ctl.of(screen.id) : null
    readonly property bool settable: !!screen && screen.kind !== "virtual" && screen.on && info !== null
    readonly property string state: {
        const s = screen
        if (!s) return ""
        const bits = []
        if (s.main) bits.push("Main display: workspaces 1–9")
        if (s.away) bits.push("Away: out of the pointer's reach")
        if (s.note !== "") bits.push(s.note)
        bits.push("looks like " + s.w + " × " + s.h)
        return bits.join("  ·  ")
    }

    // Every choice in one list, so j k go through them all: { section, set (what use() changes), value, label, note, on }
    readonly property var options: {
        if (!settable) return []
        const auto = info.savedMode === null, out = []
        out.push({ section: "Resolution", set: "mode", value: "auto", label: "Automatic", note: "the display's own", on: auto })
        for (const m of info.resolutions)
            out.push({ section: "Resolution", set: "mode", value: m, label: m.replace("x", " × "),
                       note: auto && info.resolution === m ? "now" : "", on: !auto && info.resolution === m })
        for (const s of info.scales)
            out.push({ section: "Scale", set: "scale", value: s.value, label: "Looks like " + s.size,
                       note: "scale " + +s.value.toFixed(2), on: Math.abs(s.value - info.scale) < 0.01 })
        if (info.rates.hz.length < 2) return out
        for (const hz of info.rates.hz)
            out.push({ section: "Refresh rate", set: "rate", value: hz, label: Math.round(hz) + " Hz", note: "",
                       on: info.rates.chosen !== "auto" && Math.abs(hz - info.rates.chosen) < 0.01 })
        out.push({ section: "Refresh rate", set: "rate", value: "auto", label: "Automatic", note: "the display's preferred",
                   on: info.rates.chosen === "auto" })
        return out
    }
    // Only a real change makes the rows anew: a poll with the same answer keeps the pick and the pointer's row
    property var shown: []
    onOptionsChanged: {
        if (JSON.stringify(options) !== JSON.stringify(shown)) shown = options
        index = Math.min(index, options.length - 1)
        if (wanted && options.length) Qt.callLater(goTo)
    }
    property int index: -1                  // the keys' choice: none until j k
    readonly property string screenId: screen ? screen.id : ""
    onScreenIdChanged: { index = -1; flick.contentY = 0 }
    function pick(i) { index = i; Qt.callLater(inSight) }
    function use(i) {
        const o = options[i]
        if (!o || o.on) return
        if (o.set === "mode") ctl.setMode(screen.id, o.value)
        else if (o.set === "scale") ctl.setScale(screen.id, o.value)
        else ctl.setRate(screen.id, o.value)
    }
    // A section asked for: on its choice in use, once the display's settings have been read
    property string wanted: ""
    onWantedChanged: if (wanted && options.length) Qt.callLater(goTo)
    function goTo() {
        const of = options.map((o, i) => ({ i: i, o: o })).filter(x => x.o.section === wanted)
        wanted = ""
        if (of.length) pick((of.find(x => x.o.on) || of[0]).i)
    }
    function inSight() {
        const row = rows.itemAt(index)
        if (!row) return
        const y = row.mapToItem(col, 0, 0).y
        if (y < flick.contentY) flick.contentY = Math.max(0, y)
        else if (y + row.height > flick.contentY + flick.height)
            flick.contentY = Math.min(y + row.height - flick.height, flick.contentHeight - flick.height)
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: col.height + 18
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: flick; step: 60 }

        Column {
            id: col
            width: flick.width

            Text {
                x: root.c.rowPad; width: parent.width - 2 * x
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.screen ? root.screen.name : ""
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
            }
            Text {
                x: root.c.rowPad; width: parent.width - 2 * x
                topPadding: 4
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.state
                color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
            Flow {
                x: root.c.rowPad; width: parent.width - 2 * x
                visible: mainButton.visible || awayButton.visible
                topPadding: 10
                AppButton {
                    id: mainButton
                    visible: !!root.screen && root.screen.kind !== "virtual" && !root.screen.main
                    c: root.c; glyph: "panel-top"; label: "Make main"; tipAlign: "left"
                    tip: "Workspaces 1–9 on this display"; keys: "m"
                    onClicked: root.makeMain()
                }
                AppButton {
                    id: awayButton
                    visible: !!root.screen && root.screen.kind === "virtual"
                    c: root.c; glyph: root.screen && root.screen.away ? "monitor" : "archive"; tipAlign: "left"
                    label: root.screen && root.screen.away ? "Bring back" : "Put away"
                    tip: root.screen && root.screen.away ? "Back beside your displays" : "Out of the pointer's reach"; keys: "a"
                    onClicked: root.toggleAway()
                }
            }

            // Why there is nothing to set
            Text {
                visible: !!root.screen && !root.settable
                x: root.c.rowPad; width: parent.width - 2 * x
                wrapMode: Text.Wrap; topPadding: 12
                textFormat: Text.PlainText
                text: !root.screen ? "" : root.screen.kind === "virtual"
                      ? "Its size is the device's: Other displays › " + root.screen.name + " › Size"
                      : !root.screen.on ? "Its resolution, scale and refresh rate show here while it is on" : "Reading its settings…"
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
            }

            Repeater {
                id: rows
                model: root.shown
                OptionRow {
                    required property var modelData
                    required property int index
                    c: root.c
                    width: col.width
                    heading: index > 0 && root.shown[index - 1].section === modelData.section ? "" : modelData.section
                    option: modelData
                    selected: root.index === index
                    active: root.activeFocus
                    onClicked: { root.index = index; root.forceActiveFocus(); root.use(index) }
                }
            }
        }
    }
}
