import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The song's own settings (⌘,): its name (the file's too), Revert, its length and tempo (a slider: its length reads as
// the range). The two effects every track sends to are the Mixer's Master column's (MasterFx.qml, #5339). At the kit's
// larger sizes, as the transport bar (#5316): labels of the main text's size, large chips, a taller name field.
AppPanel {
    id: panel
    property var project: null
    property bool canRevert: false
    signal edit(var changes)
    signal rename(string name)
    signal revert()
    signal started()
    signal finished()
    signal done()
    cardWidth: 640
    onOutsideTapped: done()
    Keys.onPressed: e => { if (e.key === Qt.Key_Escape) { panel.done(); e.accepted = true } }
    onVisibleChanged: if (visible) nameField.forceActiveFocus()

    // The name, which renames the song's file too (with its WAV), as Rename in the songs (⌘O) does: the same path
    // (SongFiles.rename), so the two never differ. A name taken or bad is refused there (a toast) and the field shows
    // the song's own again. Revert beside it: the song as it was opened (#5310), lit while it differs
    RowLayout {
        width: parent.width
        spacing: 12
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 44
            radius: 8
            color: "transparent"; border.color: nameField.activeFocus ? panel.c.primary : panel.c.line
            TextInput {
                id: nameField
                objectName: "songName"
                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                verticalAlignment: TextInput.AlignVCenter
                clip: true
                text: panel.project ? panel.project.name : ""
                font.family: panel.c.font; font.pixelSize: Theme.size.large; color: panel.c.title
                selectionColor: panel.c.textSel; selectedTextColor: panel.c.textSelText
                onEditingFinished: {
                    const name = text.trim()
                    if (panel.project && name && name !== panel.project.name) panel.rename(name)
                    // Back to the song's name: the new one once the rename is done, the old one if it is refused
                    text = Qt.binding(() => panel.project ? panel.project.name : "")
                }
                Keys.onReturnPressed: panel.done()
            }
        }
        AppButton {
            objectName: "revert"
            c: panel.c
            large: true
            glyph: "history"
            label: "Revert"
            enabled: panel.canRevert
            tip: "Back to the song as it was when you opened it (⌘Z takes it back)"
            onClicked: panel.revert()
        }
    }

    RowLayout {
        width: parent.width
        spacing: 14
        Text { text: "Length"; font.family: panel.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium; color: panel.c.title }
        Repeater {
            // The song's own length among them when it is another (a new song's frame is 40 bars, #5329)
            model: {
                const l = [4, 8, 16, 32, 64], b = panel.project ? panel.project.bars : 8
                return l.indexOf(b) >= 0 ? l : l.concat([b]).sort((x, y) => x - y)
            }
            delegate: Chip {
                required property int modelData
                c: panel.c
                large: true
                text: modelData + " bars"
                on: panel.project !== null && panel.project.bars === modelData
                onClicked: panel.edit({ bars: modelData })
            }
        }
    }
    RowLayout {
        width: parent.width
        spacing: 14
        Text { text: "Beats in a bar"; font.family: panel.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium; color: panel.c.title }
        Repeater {
            model: [3, 4, 5, 6, 7]
            delegate: Chip {
                required property int modelData
                c: panel.c
                large: true
                text: modelData
                on: panel.project !== null && panel.project.beatsPerBar === modelData
                onClicked: panel.edit({ beatsPerBar: modelData })
            }
        }
    }
    MacroSlider {
        width: parent.width
        c: panel.c
        large: true
        label: "Tempo " + (panel.project ? Math.round(panel.project.tempo) : "") + " BPM"; from: "40"; to: "240"
        value: panel.project ? (panel.project.tempo - 40) / 200 : 0
        reset: 0.35
        showValue: false
        onStarted: panel.started(); onFinished: panel.finished()
        onMoved: v => panel.edit({ tempo: Math.round(40 + v * 200) })
    }
}
