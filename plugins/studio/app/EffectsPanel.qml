import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "effects.js" as Effects

// The picked track's own effects (#5299), the bottom panel's Effects page (Studio.qml): the chain at the left
// (EffectChain.qml: pick one, switch it on or off, + Effect), the picked effect's presets beside it (PresetList.qml,
// as the synth's), and its knobs (Knob.qml, one size) under its name, with moving it earlier or later in the chain and
// taking it away. A preset sets every knob, which can then be turned; a knob's units show over it as it is turned.
// "+ Effect" lists the effects, and under Chains a few that go together, which take the place of the track's.
Item {
    id: panel
    required property QtObject c
    required property QtObject song
    property var track: null
    property int current: 0
    property var ghosts: ({})              // where a MIDI keyboard's uncaught knobs are, by knob (Recorder.qml, #5321)
    objectName: "effectsPanel"
    clip: true

    readonly property var effects: track && track.effects ? track.effects : []
    readonly property int picked: effects.length ? Math.max(0, Math.min(current, effects.length - 1)) : -1
    readonly property var fx: picked >= 0 ? effects[picked] : null
    readonly property var def: fx ? Effects.byType(fx.type) : null

    // Another track: its first effect
    readonly property int trackId: track ? track.id : -1
    onTrackIdChanged: current = 0
    // The Sound page shown (a click on its tab, `e`): the menu doesn't stay open over it
    onVisibleChanged: if (!visible && menu.shown) menu.close()

    function add(type, preset) {
        const j = song.addEffect(song.picked, type, preset)
        if (j >= 0) current = j
    }
    function chain(name) { song.setChain(song.picked, name); current = 0 }
    function remove() { song.removeEffect(song.picked, picked); current = Math.max(0, picked - 1) }
    function move(d) { current = song.moveEffect(song.picked, picked, d) }
    // The effect before or after (a Launchkey's Shift + Track ◀ ▶), stopping at the ends
    function step(d) { if (effects.length) current = Math.max(0, Math.min(effects.length - 1, picked + d)) }

    // The menu: the effects, then Chains › (a level of its own, AppMenu's opens)
    readonly property var glyphs: ({ eq: "sliders-horizontal", compressor: "gauge", drive: "flame", chorus: "waves",
        phaser: "orbit", flanger: "wind", filter: "filter", bitcrusher: "grid-3x3", delay: "repeat", reverb: "church" })
    function menuRows() {
        const rows = Effects.LIST.map(d => ({ id: d.type, text: d.name, glyph: glyphs[d.type] }))
        rows.push({ id: "chains", text: "Chains", glyph: "layers", opens: true, line: true })
        return rows
    }
    function menuPicked(item) {
        if (item.id === "chains") {
            menu.backable = true
            menu.title = "Chains"
            menu.hint = "In place of this track's effects"
            menu.menuWidth = 380
            menu.turn(Effects.CHAINS.map(ch => ({ id: "chain:" + ch.name, text: ch.name, glyph: "layers",
                detail: ch.effects.map(e => Effects.byType(e.type).name).join(" · ") })))
        } else if (item.id.indexOf("chain:") === 0) chain(item.id.slice(6))
        else add(item.id)
    }
    function effectsLevel() { menu.backable = false; menu.title = ""; menu.hint = ""; menu.menuWidth = 260 }
    function openMenu(from) { effectsLevel(); menu.open(from, menuRows()) }
    AppMenu {
        id: menu
        c: panel.c
        search: false
        menuWidth: 260
        maxRows: 12
        rowHeight: 38                   // Studio's menus at the kit's larger sizes (#5316)
        textSize: Theme.size.lead
        onPicked: item => panel.menuPicked(item)
        onWentBack: { panel.effectsLevel(); menu.turn(panel.menuRows()) }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 16

        EffectChain {
            id: chainList
            Layout.preferredWidth: 160
            Layout.fillHeight: true
            c: panel.c
            effects: panel.effects
            current: panel.picked
            onPicked: j => panel.current = j
            onToggled: j => panel.song.setEffectOn(panel.song.picked, j, !panel.effects[j].on)
            onAddAsked: from => panel.openMenu(from)
        }
        Rectangle { Layout.fillHeight: true; width: 1; color: panel.c.divider }

        // No effects yet: what they are, in a line or two
        Text {
            visible: panel.fx === null
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 6
            wrapMode: Text.Wrap
            text: "No effects on this track yet. + Effect adds one: EQ, Compressor, Drive, Chorus, Phaser, Flanger, Filter, Bitcrusher, its own Delay or Reverb, or a chain of a few that go together. The sound goes through them in order, before the mix."
            font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.dim
        }

        PresetList {
            visible: panel.def !== null
            Layout.preferredWidth: 150
            Layout.fillHeight: true
            label: "effect"
            c: panel.c
            names: panel.def ? panel.def.presets.map(p => p.name) : []
            current: panel.fx ? Effects.presetIndex(panel.fx) : -1
            near: panel.fx && Effects.presetIndex(panel.fx) < 0 ? Effects.nearestPreset(panel.fx) : -1
            onPicked: i => panel.song.setEffectPreset(panel.song.picked, panel.picked, panel.def.presets[i].name)
        }

        ColumnLayout {
            visible: panel.fx !== null
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 4

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Text {
                    Layout.maximumWidth: 220
                    Layout.rightMargin: 8
                    elide: Text.ElideRight
                    text: panel.def ? panel.def.name : panel.fx ? panel.fx.type + " (from a newer Studio)" : ""
                    font.family: panel.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
                    color: panel.fx && panel.fx.on ? panel.c.title : panel.c.faint
                }
                Chip {
                    objectName: "effectOn"
                    c: panel.c
                    text: panel.fx && panel.fx.on ? "On" : "Off"
                    width: 52
                    on: panel.fx ? panel.fx.on : false
                    onClicked: panel.song.setEffectOn(panel.song.picked, panel.picked, !panel.fx.on)
                }
                AppIconButton {
                    c: panel.c; glyph: "arrow-up"; tip: "Earlier in the chain"
                    enabled: panel.picked > 0; opacity: enabled ? 1 : 0.35
                    onClicked: panel.move(-1)
                }
                AppIconButton {
                    c: panel.c; glyph: "arrow-down"; tip: "Later in the chain"
                    enabled: panel.picked < panel.effects.length - 1; opacity: enabled ? 1 : 0.35
                    onClicked: panel.move(1)
                }
                AppIconButton {
                    objectName: "removeEffect"
                    c: panel.c; glyph: "trash-2"; tip: "Remove this effect"
                    onClicked: panel.remove()
                }
                Item { Layout.fillWidth: true }
            }

            // Its knobs, one size, as the sound's (#5311); the value in units over the one turned
            Row {
                spacing: 6
                opacity: panel.fx && panel.fx.on ? 1 : 0.5
                Repeater {
                    model: panel.def ? panel.def.knobs : []
                    delegate: Knob {
                        required property var modelData
                        readonly property real defaultValue: panel.def.presets[0].params[modelData.k]
                        readonly property real raw: panel.fx && panel.fx.params[modelData.k] !== undefined
                                                    ? panel.fx.params[modelData.k] : defaultValue
                        width: 86
                        c: panel.c
                        label: modelData.label
                        reset: defaultValue
                        value: raw
                        ghost: panel.ghosts[modelData.k] !== undefined ? panel.ghosts[modelData.k] : -1
                        tip: Effects.show(panel.fx.type, modelData.k, raw)
                        onStarted: panel.song.beginGesture()
                        onFinished: panel.song.endGesture()
                        onMoved: v => panel.song.setEffectParam(panel.song.picked, panel.picked, modelData.k, v)
                    }
                }
            }
            Item { Layout.fillHeight: true }
        }
    }
}
