import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Rows.js" as Rows
import "Words.js" as Words

// Photos, Nightdrive's photo library in ~/Pictures: the timeline and the folders in the sidebar (NavSidebar), the photos
// by day beside it (PhotoGrid, with the months' bars at its edge) and one open over the whole window (Viewer). What there
// is comes from the `photos` command (Store). This file holds them together: which view shows, its header, and the
// place kept over a reload. The keys are PhotoKeys.qml's.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Photos"
        implicitWidth: 1200
        implicitHeight: 800
        color: c.bg
        onClosed: { place.save(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Place { id: place; onReadChanged: if (step >= 0) grid.step = Math.min(step, grid.steps - 1) }
        KeyHelp { id: keyHelp }
        Store { id: store; onArrived: name => win.arrived(name) }

        // The views ------------------------------------------------------------------------------------------------------
        property string view: ""                // as Store has it
        readonly property var folder: store.folders.find(f => f.folder === view) || null
        readonly property string name: view === "" ? "Timeline" : view === store.trash ? "Trash" : view.slice(view.lastIndexOf("/") + 1)
        property var left: ({})                 // view → where it was left: { y, file }
        property var going: null                // the photo to pick in the view that comes
        function show(name, file) {
            if (viewer.open) viewer.close()
            if (name === view && !file) return
            if (name !== view) left[view] = { y: grid.contentY, file: grid.file }
            going = file ? { y: 0, file: file, seek: true } : left[name] || {}
            view = name
            store.open(name)
            if (store.ready) arrived(name)
        }
        // A view's photos came: a new view from where it was left, the same one with every photo staying in its place
        function arrived(name) {
            if (name !== view) return
            if (going) {
                const g = going
                // A library still being gone through has none yet: where to go is kept for when they come
                if (store.photos.length || !store.reading) going = null
                grid.show(store.photos, g.y, g.file)
                if (g.seek && grid.index >= 0) grid.pick(grid.index)
                if (g.open && grid.index >= 0) viewer.show(grid.index)
            } else grid.photos = store.photos
            if (!keep.live) keep.done()
        }
        // The folder shown went, on the disk or from an unfolded one's reach: the timeline
        Connections {
            target: store
            function onFoldersChanged() { if (win.view && win.view !== store.trash && !win.folder) win.show("") }
        }

        // The photo's place over a reload of the app's files
        AppKeep {
            id: keep
            name: "photos"
            wait: true
            state: ({ view: win.view, y: grid.contentY, file: grid.file, open: viewer.open })
            onLoaded: k => {
                win.going = k ? { y: k.y, file: k.file, open: k.open } : {}
                if (k && k.view) { win.view = k.view; store.open(k.view) }
                else if (store.ready) win.arrived("")
            }
        }

        IpcHandler {
            target: "photos"
            // A view by its folder's path, "" the timeline; a photo of the shown view opened by its path; a size step
            function view(name: string): void { win.show(name) }
            function open(file: string): void { const i = grid.lay.at.get(file); if (i !== undefined) viewer.show(i) }
            function size(step: int): void { grid.zoomTo(step) }
            function state(): string {
                return JSON.stringify({ view: win.view, count: grid.count, index: grid.index, file: grid.file, step: grid.step, y: Math.round(grid.contentY),
                                        height: Math.round(grid.view.contentHeight), open: viewer.open ? viewer.photo.file : "", zoom: Math.round(viewer.stage.zoom * 100) / 100,
                                        whole: viewer.stage.front.whole, read: [viewer.stage.front.read.width, viewer.stage.front.read.height], failed: viewer.stage.front.failed,
                                        timeline: store.timelineCount, info: place.info, reading: store.reading, strip: grid.strip, wrong: store.wrong })
            }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            PhotoKeys {
                id: keys
                c: win.look
                sheet: sheet
                grid: grid
                viewer: viewer
                side: nav
                onViewPicked: v => win.show(v)
            }
            NavSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : win.look.compact ? 204 : 236
                Layout.fillWidth: keys.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                place: place
                view: win.view
                onPicked: v => { win.show(v); keys.toList() }
            }
            ColumnLayout {
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: win.look.compact ? 12 : 16
                AppPageHeader {
                    id: header
                    Layout.fillWidth: true
                    z: 1                        // its tips lie over the photos
                    c: win.look
                    indent: win.width < 520 ? 16 : win.look.pad + 16
                    title: win.name
                    subtitle: {
                        if (!grid.count) return ""
                        const m = grid.lay.months[Rows.monthAt(grid.lay, grid.contentY + 60)]
                        return (m ? Regional.format(m.key + "-01", "month") + "  ·  " : "") + Words.photos(grid.count)
                    }
                    AppHeaderButton { c: win.look; visible: !keys.navShown; glyph: "panel-left"; tip: "Sidebar"; keys: "Tab"; tipAlign: "right"; onClicked: keys.toSidebar() }
                    AppHeaderButton { c: win.look; visible: grid.count > 0; glyph: "minus"; tip: "Smaller"; keys: "⌘−"; tipAlign: "right"; onClicked: grid.zoom(-1) }
                    SizeSlider { c: win.look; visible: grid.count > 0 && win.width >= 520; steps: grid.steps; step: grid.step; onPicked: n => grid.zoomTo(n) }
                    AppHeaderButton { c: win.look; visible: grid.count > 0; glyph: "plus"; tip: "Larger"; keys: "⌘+"; tipAlign: "right"; onClicked: grid.zoom(1) }
                }
                PhotoGrid {
                    id: grid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    focus: true
                    c: win.look
                    store: store
                    edge: header.indent
                    onStepChanged: place.step = step
                    onOpened: i => viewer.show(i)
                    MonthBars { anchors { right: parent.right; top: parent.top; bottom: parent.bottom } c: win.look; grid: grid }
                    AppEmpty {
                        anchors.centerIn: parent
                        visible: store.ready && !grid.count
                        c: win.look
                        danger: store.wrong !== ""
                        title: store.wrong ? "Photos can’t be shown" : win.view === store.trash ? "Trash is empty"
                             : store.reading ? "Reading your photos…" : win.view === "Screenshots" ? "No screenshots"
                             : win.view === "" ? "No photos yet" : "Nothing here yet"
                        text: store.wrong ? store.wrong : store.reading && win.view !== store.trash ? "" : win.view === store.trash ? ""
                            : win.view === "Screenshots" ? "They come here as you take them"
                            : win.view === "" ? "What you put in " + nav.where + " shows here, by the day it was taken"
                            : "Photos you put in this folder show here"
                    }
                }
            }
        }

        Viewer {
            id: viewer
            anchors.fill: parent
            c: win.look
            store: store
            grid: grid
            info: place.info
            onInfoToggled: place.info = !place.info
            onFolderAsked: (folder, file) => win.show(folder, file)
        }
        AppMouseNav { enabled: viewer.open; onBack: viewer.close() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
    }

    AppReload {}
}
