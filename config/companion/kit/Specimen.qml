import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.kit

// The desktop's side of the web kit's comparison page (compare.py): the kit's parts that have a web twin, drawn with
// specimen.json's content at KIT_W x KIT_H, offscreen, each part saved as KIT_OUT/desk-<part>.png and the whole as
// desk-frame.png. compare.py runs it as a Quickshell config of its own (this file as shell.qml beside links to the
// kit, Theme and Icons). The web side draws the same content with the twins (drive.mjs), so the two read side by side.
FloatingWindow {
    id: win
    readonly property int w: Number(Quickshell.env("KIT_W")) || 1280
    readonly property int h: Number(Quickshell.env("KIT_H")) || 800
    readonly property string out: Quickshell.env("KIT_OUT") || "/tmp"
    readonly property var d: JSON.parse(Quickshell.env("KIT_DATA") || "{}")
    implicitWidth: w
    implicitHeight: h

    // As the apps do (Notes' shell.qml): a small window has less room at the edges. Named look, not c: a Repeater's
    // delegate with required properties reads `c: c` as its own c
    AppLook { id: look; compact: win.w < 900 }

    Rectangle {
        id: frame
        width: win.w
        height: win.h
        color: look.solid

        RowLayout {
            anchors.fill: parent
            spacing: 0

            AppSidebar {
                id: sidebar
                c: look
                title: win.d.title || ""
                Layout.preferredWidth: 250         // appframe.css .af-side's width
                Layout.fillHeight: true
                Repeater {
                    model: win.d.rows || []
                    AppNavRow {
                        required property var modelData
                        c: look; glyph: modelData.glyph; label: modelData.label; count: modelData.count || ""
                        selected: !!modelData.selected
                        Layout.fillWidth: true
                    }
                }
                AppNavSection { c: look; text: win.d.section || "" }
                Repeater {
                    model: win.d.tags || []
                    AppNavRow {
                        required property var modelData
                        c: look; glyph: modelData.glyph; label: modelData.label; count: modelData.count || ""
                        Layout.fillWidth: true
                    }
                }
                Item { Layout.fillHeight: true }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 18

                AppPageHeader {
                    id: head
                    c: look
                    Layout.fillWidth: true
                    title: win.d.head ? win.d.head.title : ""
                    subtitle: win.d.head ? win.d.head.subtitle : ""
                    AppButton {
                        c: look; strong: true; large: true
                        glyph: win.d.head ? win.d.head.action.glyph : ""
                        label: win.d.head ? win.d.head.action.label : ""
                    }
                }

                Row {
                    id: buttons
                    Layout.leftMargin: look.pad + 16
                    spacing: 8
                    Repeater {
                        model: win.d.buttons || []
                        AppButton {
                            required property var modelData
                            c: look; glyph: modelData.glyph; label: modelData.label
                            strong: !!modelData.strong; quiet: !!modelData.quiet
                        }
                    }
                }

                // In a box 80 % of the column's width, as the web's floating field (floatsearch.css)
                Rectangle {
                    id: search
                    Layout.preferredWidth: Math.round(parent.width * 0.8)
                    Layout.alignment: Qt.AlignHCenter
                    implicitHeight: 44
                    radius: 10
                    color: look.raised
                    AppSearchField {
                        c: look
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        placeholder: win.d.search || "Search"
                    }
                }

                Item { Layout.fillHeight: true }
            }
        }
    }

    // The parts one at a time (grabToImage is asynchronous), then the whole, then quit
    readonly property var parts: [["frame", frame], ["sidebar", sidebar], ["head", head], ["buttons", buttons], ["search", search]]
    function grab(i) {
        if (i >= parts.length) { Qt.quit(); return; }
        // A part that fails is left out, and compare.py names it as not drawn
        if (!parts[i][1].grabToImage(r => { r.saveToFile(out + "/desk-" + parts[i][0] + ".png"); grab(i + 1); }))
            grab(i + 1);
    }
    Timer { interval: 1200; running: true; onTriggered: win.grab(0) }    // the fonts and the layout settled
}
