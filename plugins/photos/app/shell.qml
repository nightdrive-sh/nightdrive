import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "CloudWords.js" as CloudWords
import "Words.js" as Words

// Photos, Nightdrive's photo library in ~/Pictures: the timeline and the folders in the sidebar (NavSidebar), the photos
// by day beside it (PhotoGrid, with the months' bars at its edge) and one open over the whole window (Viewer). What there
// is comes from the `photos` command (Store), and what is done to them is PhotoActions.qml's. This file holds them
// together: which view shows, the panels over it, and the place kept over a reload. The keys are PhotoKeys.qml's.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Photos"
        implicitWidth: 1200
        implicitHeight: 800
        color: c.bg
        onClosed: keep.close()

        AppLook { id: c; compact: win.width < 900 }
        readonly property QtObject look: c
        Place { id: place; onReadChanged: if (step >= 0) grid.step = Math.min(step, grid.steps - 1) }
        KeyHelp { id: keyHelp }
        Store { id: store; onArrived: name => win.arrived(name) }
        Cloud { id: cloud; store: store; toast: toast }
        ICloud { id: icloud; store: store; toast: toast }
        FetchNow { id: fetchNow; icloud: icloud; cloud: cloud; toast: toast; onSignInAsked: win.showICloud() }

        // The views ------------------------------------------------------------------------------------------------------
        property string view: ""                // as Store has it
        readonly property var folder: store.folders.find(f => f.folder === view) || null
        readonly property string name: view === "" ? "Timeline" : view === store.trash ? "Trash" : Words.name(view)
        property var left: ({})                 // view → where it was left: { y, file }
        property var going: null                // the photo to pick in the view that comes
        property string putBack: ""             // the photo that the start opened again, until the library has been gone through
        // Later: the answer that makes them current is still to be shown, and may be the one without it
        Connections { target: store; function onCurrentChanged() { Qt.callLater(() => { if (store.current) win.putBack = "" }) } }
        function show(name, file) {
            if (viewer.open) viewer.close()
            if (name === view && !file) return
            if (name !== view && store.ready) left[view] = { y: grid.contentY, file: grid.file }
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
                grid.show(store.photos, g.y, g.file, g.top)
                if (g.seek && grid.index >= 0) grid.pick(grid.index)
                if (g.open && g.file && grid.file === g.file) { viewer.show(grid.index); putBack = g.file }
            } else {
                // The index has a photo deleted while the window was away until the library is gone through. Another one in
                // its place would be one the user never opened (#5998)
                if (putBack && viewer.open && viewer.photo.file === putBack && !store.held && !grid.became[putBack] && !store.photos.some(p => p.file === putBack)) viewer.gone()
                grid.photos = store.photos
            }
            if (!going && !keep.live) keep.done()
        }
        // One in the other's place: a notification's Open may come while either is there
        function showSettings() { cloudPanel.visible = false; settings.open() }
        property bool cloudAsked: false     // before it was known how it stands: a notification's Open may have started Photos
        function showCloud() {
            cloudAsked = cloud.status === null
            if (cloudAsked) return
            if (!cloud.on) { showSettings(); return }
            for (const p of [boxPanel, settings]) if (p.visible) p.close()
            cloudPanel.open()
        }
        Connections { target: cloud; function onStatusChanged() { if (win.cloudAsked) win.showCloud() } }
        // iCloud's settings, or signing in when Apple asks for it again (a notification's Open, the sidebar's row)
        property bool icloudAsked: false
        function showICloud() {
            icloudAsked = icloud.status === null
            if (icloudAsked) { icloud.refresh(); return }
            for (const p of [boxPanel, cloudPanel, settings]) if (p.visible) p.close()
            if (signIn.visible) return
            settings.tab = "icloud"
            if (icloud.again) signIn.open(); else settings.open()
        }
        Connections { target: icloud; function onStatusChanged() { if (win.icloudAsked) win.showICloud() } }
        function leave() { if (view && view !== store.trash && store.folders.length && !folder) show("") }
        // A panel closed: the keys where they were before it
        function keysBack(panel) { (panel.focusBefore || grid).forceActiveFocus() }
        // The folder shown went, on the disk or from an unfolded one's reach: the timeline
        Connections {
            target: store
            function onFoldersChanged() { win.leave() }
            // One that wasn't there to begin with (the view kept over a reload): the folders needn't change for it
            function onWrongChanged() { if (store.wrong) Qt.callLater(win.leave) }
        }

        IpcHandler {
            target: "photos"
            // A view by its folder's path, "" the timeline; a photo of the shown view opened by its path; a size step
            function view(name: string): void { win.show(name) }
            function open(file: string): void { const i = grid.lay.at.get(file); if (i !== undefined) viewer.show(i) }
            function size(step: int): void { grid.zoomTo(step) }
            function openSettings(): void { if (win.going) win.going.open = false; win.showSettings() }        // the kit's `photos settings`
            function openCloud(): void { if (win.going) win.going.open = false; win.showCloud() }
            function openICloud(): void { if (win.going) win.going.open = false; win.showICloud() }
            function openStorageBox(): void { boxPanel.open() }
            function state(): string {
                return JSON.stringify({ view: win.view, count: grid.count, index: grid.index, file: grid.file, step: grid.step, y: Math.round(grid.contentY),
                                        height: Math.round(grid.view.contentHeight), open: viewer.open ? viewer.photo.file : "", zoom: Math.round(viewer.stage.zoom * 100) / 100,
                                        whole: viewer.stage.front.whole, read: [viewer.stage.front.read.width, viewer.stage.front.read.height], failed: viewer.stage.front.failed,
                                        timeline: store.timelineCount, trash: store.trashCount, marks: grid.marks.count, busy: acts.busy, toast: toast.text, dragged: drag.photos.length,
                                        folders: store.folders.map(f => f.folder + (f.hidden ? " (hidden)" : "")), info: place.info, reading: store.reading, waiting: empty.shown, strip: grid.strip, wrong: store.wrong || store.trouble,
                                        cloud: cloud.state, cloudBusy: cloud.busy, icloud: icloud.state, icloudRow: icloud.row, icloudBusy: icloud.busy, fetching: fetchNow.busy })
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
                acts: acts
                menu: menu
                onViewPicked: v => win.show(v)
                onSettingsAsked: win.showSettings()
                onQuitAsked: keep.close()
                onFetchAsked: fetchNow.go()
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
                onMenuAsked: (v, item, at) => menu.row(v, item, at)
                onNewFolderAsked: acts.askNewFolder("")
                cloud: cloud.state
                onCloudAsked: win.showCloud()
                icloud: icloud.row
                onIcloudAsked: win.showICloud()
                onSettingsAsked: win.showSettings()
            }
            ColumnLayout {
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: win.look.compact ? 12 : 16
                PhotoHeader {
                    id: header
                    Layout.fillWidth: true
                    z: 1                        // its tips lie over the photos
                    c: win.look
                    grid: grid
                    acts: acts
                    view: win.view
                    room: win.width
                    indent: win.width < 520 ? 16 : win.look.pad + 16
                    title: win.name
                    sidebarShown: keys.navShown
                    onSidebarAsked: keys.toSidebar()
                }
                PhotoGrid {
                    id: grid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    focus: true
                    c: win.look
                    store: store
                    edge: header.indent
                    trash: acts.inTrash
                    ghost: drag
                    onMenuAsked: (photo, item, at) => { if (photo) menu.photos(item, at) }
                    onStepChanged: place.step = step
                    onOpened: i => viewer.show(i)
                    MonthBars { anchors { right: parent.right; top: parent.top; bottom: parent.bottom } c: win.look; grid: grid }
                    GridEmpty {
                        id: empty
                        anchors.fill: parent
                        c: win.look
                        store: store
                        grid: grid
                        view: win.view
                        where: nav.where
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
            acts: acts
            ghost: drag
            onMenuAsked: (item, at) => menu.photos(item, at)
            info: place.info
            onInfoToggled: place.info = !place.info
            onFolderAsked: (folder, file) => win.show(folder, file)
        }
        // The sidebar for a drag where it isn't in sight: in a narrow window, or under an open photo
        Item {
            id: drawer
            // In the Loader's own component `store: store` would be the sidebar's own property
            readonly property var parts: ({ store: store, place: place })
            readonly property bool wanted: drag.active && (viewer.open || !keys.navShown)
            property real shown: wanted ? 1 : 0
            Behavior on shown { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
            width: win.look.compact ? 204 : 236
            height: parent.height
            x: (shown - 1) * width
            z: 5
            // The sidebar's own ground lets the window's through: here the photos would show behind its rows
            Rectangle { anchors.fill: parent; visible: drawer.shown > 0; color: win.look.solid }
            Loader {
                id: slid
                anchors.fill: parent
                active: drawer.shown > 0
                sourceComponent: NavSidebar { c: win.look; store: drawer.parts.store; place: drawer.parts.place; view: win.view }
            }
        }
        PhotoDrag { id: drag; c: win.look; store: store; acts: acts; bar: drawer.wanted ? slid.item : nav }
        PhotoActions {
            id: acts
            store: store
            grid: grid
            viewer: viewer
            toast: toast
            confirm: confirm
            prompt: prompt
            movePanel: movePanel
            cloud: cloud
            onViewAsked: v => win.show(v)
            // A folder made in one that is folded shows
            onFolderMade: f => { const over = Words.folder(f); if (over && !place.unfolded.includes(over)) place.fold(over) }
        }
        PhotoMenu { id: menu; c: win.look; acts: acts; cloud: cloud; store: store; viewer: viewer; grid: grid }
        MovePanel { id: movePanel; anchors.fill: parent; c: win.look; behind: content; store: store; onClosed: win.keysBack(movePanel) }
        AppPrompt { id: prompt; anchors.fill: parent; c: win.look; behind: content; okLabel: "Make"; onClosed: win.keysBack(prompt) }
        CloudPanel {
            id: cloudPanel
            c: win.look; behind: content; cloud: cloud
            onClosed: win.keysBack(cloudPanel)
            onSettingsAsked: win.showSettings()
            onTakeOverAsked: confirm.ask("Write this library from this computer?",
                "Only one computer can. Do this when " + cloud.writer + " is out of use: photos there that haven’t been sent yet stay only on it, and it can’t send any more. The photos on this computer go to the cloud too from then on.",
                "Write It from Here", () => cloud.takeOver(), "cloud-upload")
            onDeletedAsked: (n, key) => confirm.ask("Were these " + Words.photos(n) + " deleted?",
                "The cloud’s copies then go to its trash, where they stay for 30 days. If they are on a disk that is away, cancel and connect it.",
                "They Were Deleted", () => cloud.start("upload", ["--deleted", "--if-held", key]))
        }
        SettingsPanel {
            id: settings
            c: win.look; behind: content; cloud: cloud; icloud: icloud
            onClosed: win.keysBack(settings)
            onSignInAsked: signIn.open()
            onSignOutAsked: confirm.ask("Sign out of iCloud?",
                "New photos then stay in iCloud, and fetching them by themselves is turned off: turn it on again once you have signed in. The photos that have come stay here, and nothing changes in iCloud.", "Sign Out", () => icloud.signOut(), "log-out")
            onBoxAsked: boxPanel.open()
            onDetailsAsked: win.showCloud()
            onLeavingAsked: confirm.ask("Stop looking at " + cloud.writer + "’s library?",
                "Its photos leave this computer’s timeline. Nothing changes in the cloud, nor in this computer’s own photos.", "Stop", () => { settings.close(); cloud.leave() }, "eye-off")
            onRemovalAsked: limit => confirm.ask("Keep only the newest " + CloudWords.size(limit) + " of originals here?",
                "The oldest over that leave this computer at the end of each upload, each after its copy has been read back. The cloud then has their only copy, so keep another one somewhere else too.",
                "Make Room", () => { cloud.set(["free", "on", "--limit", Math.max(1, Math.round(limit / 1e3)) + "KB"]); settings.saved(); cloud.start("upload", cloud.status.auto ? ["--auto"] : []) }, "cloud")
        }
        ICloudSignIn {
            id: signIn
            c: win.look; behind: content; icloud: icloud
            onClosed: win.keysBack(signIn)
            // Opened over Settings or, from a notification, without it: opened now, it takes the keys itself
            onSettled: { settings.tab = "icloud"; if (settings.visible) win.keysBack(signIn); else settings.open() }
        }
        StorageBoxPanel { id: boxPanel; c: win.look; behind: content; cloud: cloud; onClosed: win.keysBack(boxPanel); onSettled: win.keysBack(boxPanel) }
        AppConfirm {
            id: confirm
            property var then: null
            function ask(q, more, word, f, sign) { question = q; detail = more; action = word; glyph = sign || "trash-2"; then = f }
            anchors.fill: parent
            c: win.look
            behind: content
            visible: then !== null
            onAnswered: ok => { const f = then; then = null; win.keysBack(confirm); if (ok && f) f() }
        }
        AppToast { id: toast; c: win.look }
        AppMouseNav { enabled: viewer.open; swipe: false; onBack: viewer.close() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
    }

    // Where the window is, over a restart, a crash and a reload on save (#5906)
    PhotosKeep { id: keep; win: win; grid: grid; viewer: viewer; store: store; onSaving: place.save() }
    AppReload {}
}
