//@ pragma EnableQtWebEngineQuick
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Maps (#5929): a map of the world from OpenStreetMap's data, in the desk's colours. The map is MapView (its drawing
// WebMap and web/), the sidebar MapsSidebar; this file holds the window together: its keys (kit/AppKeys, their sheet
// KeyHelp), its place and the IPC. The pragma above is Nightdrive's Quickshell's (0.3.2-4 on): it makes a WebEngineView
// possible, and an older one only warns about it.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Maps"
        implicitWidth: 1200
        implicitHeight: 780
        color: c.bg
        onClosed: { place.close(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        property int page: 0
        // The map's own light or dark, once chosen (t); until then the desk's: light on a light background
        property string shade: ""
        readonly property bool light: shade ? shade === "light" : c.solid.hslLightness > 0.5
        function turnLight() { shade = light ? "dark" : "light" }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "maps"
                c: win.look
                sheet: sheet; sidebar: nav; list: map; view: null
                marks: false
                navCount: nav.pages.length; navIndex: win.page
                onNavPicked: i => win.page = i
                does: ({
                    move: d => map.pan(0, d),
                    reload: () => map.reload(),
                    quit: () => { place.close(); Qt.quit() }
                })
                own: ({
                    "←": () => map.pan(-1, 0), "→": () => map.pan(1, 0),
                    "+": () => map.zoomBy(1), "=": () => map.zoomBy(1), "-": () => map.zoomBy(-1),
                    "⌘+": () => map.zoomBy(1), "⌘=": () => map.zoomBy(1), "⌘-": () => map.zoomBy(-1),
                    "0": () => map.toOpened(), "⌘0": () => map.toOpened(),
                    t: () => win.turnLight()
                })
                ownRepeats: ["+", "=", "-", "⌘+", "⌘=", "⌘-"]
            }

            MapsSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : 240
                Layout.fillWidth: keys.onePane
                z: 1
                c: win.look
                page: win.page
                onPagePicked: i => win.page = i
            }
            MapView {
                id: map
                visible: keys.listShown
                focus: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                light: win.light
                onLightAsked: win.turnLight()
                AppFloatCard {
                    c: win.look
                    visible: !keys.navShown
                    x: 16; y: 16; width: 36; height: 36
                    AppIconButton {
                        anchors.centerIn: parent
                        c: win.look; width: 28; height: 28; glyphSize: 16; hitSize: 34
                        glyph: "panel-left"; tip: "Search and places"; keys: "Tab"
                        onClicked: keys.toSidebar()
                    }
                }
            }
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
    }

    // Where the map was is what stays after the user's own close too: a map opens where one left it
    AppPlace {
        id: place
        name: "maps"
        state: ({ view: map.view, page: win.page, shade: win.shade })
        rest: state
        onLoaded: kept => {
            if (kept) {
                win.page = Math.max(0, Math.min(nav.pages.length - 1, kept.page || 0))
                win.shade = ["light", "dark"].includes(kept.shade) ? kept.shade : ""
            }
            map.place(kept ? kept.view : null)
        }
    }
    IpcHandler {
        target: "maps"
        // `maps at LAT,LNG[,ZOOM]`, and the tests: where to
        function go(lat: real, lng: real, zoom: real): bool { return map.goTo({ lat: lat, lng: lng, zoom: zoom }, 1600) }
        // Where it is, as JSON
        function where(): string {
            return JSON.stringify(Object.assign({ drawn: map.drawn, light: win.light }, map.view))
        }
    }
    // `maps restart` (kit/app.sh) asks this first
    IpcHandler { target: "leave"; function quit(): void { place.leave(); Qt.quit() } }
    AppReload {}
}
