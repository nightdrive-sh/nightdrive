import QtQuick
import qs
import qs.kit
import "Colours.js" as Colours

// A light's colour and warmth (#5068): the warmths it takes as a slider from warm to cool, and colours to pick from, each
// for a light that has it. It changes at once, the lamp being the preview; ⏎ or Esc closes. Keys: ← → (h l) the warmth or
// the colour, ↑ ↓ (j k) between the two.
AppPanel {
    id: root
    required property QtObject store
    property string entity: ""
    property string name: ""
    readonly property var light: entity ? store.stateOf(entity) : null
    readonly property bool warms: !!light && !!light.warm
    readonly property bool colours: !!light && light.coloured
    property bool inWarmth: true
    property int colourAt: 0
    readonly property int step: 250       // kelvin a key
    readonly property real kelvin: warms ? light.warmth || (light.warm[0] + light.warm[1]) / 2 : 0
    signal closed()
    visible: entity !== ""
    cardWidth: 400
    spacing: 14

    function show(id, title) {
        const l = store.stateOf(id)
        if (!l || l.state === "unavailable" || !(l.warm || l.coloured)) return false
        entity = id
        name = title
        inWarmth = !!l.warm && Colours.current(l) < 0 || !l.coloured
        colourAt = Math.max(0, Colours.current(l))
        forceActiveFocus()
        return true
    }
    function close() { entity = ""; closed() }
    function warm(k) { store.setTint(entity, null, Math.max(light.warm[0], Math.min(light.warm[1], k))) }
    function colour(i) { colourAt = i; store.setTint(entity, Colours.rgb(Colours.OFFERED[i].color), 0) }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        const k = e.key, d = k === Qt.Key_Left || k === Qt.Key_H ? -1 : k === Qt.Key_Right || k === Qt.Key_L ? 1 : 0
        if (k === Qt.Key_Escape || ((k === Qt.Key_Return || k === Qt.Key_Enter) && !e.isAutoRepeat)) close()
        else if (d && inWarmth) { if (warms) warm(kelvin + d * step) }
        else if (d) { const to = colourAt + d; if (to >= 0 && to < Colours.OFFERED.length) colour(to) }
        else if (k === Qt.Key_Down || k === Qt.Key_J) { if (inWarmth && colours) inWarmth = false; else if (!inWarmth && colourAt + picks.perRow < Colours.OFFERED.length) colour(colourAt + picks.perRow) }
        else if (k === Qt.Key_Up || k === Qt.Key_K) { if (!inWarmth && colourAt - picks.perRow >= 0) colour(colourAt - picks.perRow); else if (warms) inWarmth = true }
        e.accepted = true
    }

    Text {
        width: parent.width
        textFormat: Text.PlainText
        text: root.name
        elide: Text.ElideRight
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }
    Item {
        visible: root.warms
        width: parent.width; height: 30
        Rectangle {
            id: track
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width; height: 18; radius: 9
            border.width: root.inWarmth && root.c.keyboard ? 2 : 0
            border.color: root.c.primary
            readonly property var ends: root.warms ? root.light.warm : [2000, 6500]
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Colours.warmth(track.ends[0]) }
                GradientStop { position: 0.5; color: Colours.warmth((track.ends[0] + track.ends[1]) / 2) }
                GradientStop { position: 1; color: Colours.warmth(track.ends[1]) }
            }
        }
        Rectangle {
            width: 24; height: 24; radius: 12
            anchors.verticalCenter: parent.verticalCenter
            visible: !!root.light && !!root.light.warmth
            x: (parent.width - width) * Math.max(0, Math.min(1, (root.kelvin - track.ends[0]) / Math.max(1, track.ends[1] - track.ends[0])))
            color: Colours.warmth(root.kelvin || 3000)
            border.width: 3; border.color: root.c.solid
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            preventStealing: true
            property double sent: 0
            function pick(x) { root.inWarmth = true; root.warm(track.ends[0] + Math.max(0, Math.min(1, (x - 12) / (width - 24))) * (track.ends[1] - track.ends[0])) }
            onPressed: e => { sent = Date.now(); pick(e.x) }
            onPositionChanged: e => { if (pressed && Date.now() - sent > 150) { sent = Date.now(); pick(e.x) } }
            onReleased: e => pick(e.x)
        }
    }
    AppColorPick {
        id: picks
        visible: root.colours
        width: parent.width
        c: root.c
        swatches: Colours.OFFERED
        current: Colours.current(root.light)
        cursor: root.colourAt
        showCursor: !root.inWarmth && root.c.keyboard
        onClicked: i => { root.inWarmth = false; root.colour(i) }
    }
    Row {
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: "Done"; cap: "⏎"; onClicked: root.close() }
    }
}
