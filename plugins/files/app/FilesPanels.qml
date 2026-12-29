import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// What opens over a window's files now and then: the panels, the right click's menu, ⌘K, a running copy's card, the
// question before a program runs and a drag's Move or Copy. Each is made, and compiled, when first used (kit/AppLater):
// made with the window they were a sixth of its load, and showed nothing (#6253). The window's parts reach them through
// the names here, which make them; what is only asked of one (whether it shows) makes nothing. The prompt and the
// confirm stay in FilesWindow, as FileActions writes to them.
Item {
    id: root
    required property var app             // FilesWindow
    required property Item under          // the window's content, which they lie in
    required property Item behind         // what a panel dims and holds back

    readonly property var compress: ({ ask: () => compressLater.made().ask() })
    readonly property var printing: ({ ask: () => printLater.made().ask() })
    readonly property var info: ({ ask: () => infoLater.made().ask() })
    readonly property var fileMenu: ({ at: (...a) => menuLater.made().at(...a), atSpace: (...a) => menuLater.made().atSpace(...a),
                                       atCurrent: () => menuLater.made().atCurrent() })
    readonly property var dropLabel: ({ over: (...a) => dropLater.made().over(...a) })
    readonly property QtObject versions: QtObject {
        // backup.conf is there once `nightdrive backup setup` has run: without it the menu has no row. Read here, not in
        // the panel, as the menu asks before there is one
        readonly property bool configured: conf.loaded
        readonly property FileView conf: FileView {
            path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/nightdrive/backup.conf"
            watchChanges: true
            printErrors: false                // not set up is the usual case
            onFileChanged: reload()
        }
        function ask() { versionsLater.made().ask() }
        function askFolder() { versionsLater.made().askFolder() }
    }
    readonly property QtObject launch: QtObject {
        readonly property bool visible: launchLater.item !== null && launchLater.item.visible
        function open(path) { launchLater.made().open(path) }
    }
    readonly property QtObject opCard: QtObject {
        readonly property var job: cardLater.item ? cardLater.item.job : null
        readonly property bool shown: job !== null
        function turn(j, row) { cardLater.made().turn(j, row) }
        function close() { if (cardLater.item) cardLater.item.close() }
    }
    // AppKeys' goTo, an Item with show()
    readonly property Item goTo: Item { function show() { jumpLater.made().show() } }

    function given() { return { app: app, behind: behind } }
    AppLater { id: compressLater; under: root.under; file: Qt.resolvedUrl("CompressPanel.qml"); given: root.given }
    AppLater { id: printLater; under: root.under; file: Qt.resolvedUrl("PrintPanel.qml"); given: root.given }
    AppLater { id: infoLater; under: root.under; file: Qt.resolvedUrl("InfoPanel.qml"); given: root.given }
    AppLater {
        id: versionsLater
        under: root.under
        file: Qt.resolvedUrl("VersionsPanel.qml")
        given: () => Object.assign({ configured: Qt.binding(() => root.versions.configured) }, root.given())
    }
    // The window's showSettings opens it, so it is made as that first turns true, and shown only then: a panel made
    // visible has no change to take the keys on
    AppLater {
        id: settingsLater
        under: root.under
        file: Qt.resolvedUrl("SettingsPanel.qml")
        given: () => ({ win: root.app, behind: root.behind })
        onCame: item => {
            item.visibleChanged.connect(() => { if (!item.visible) root.app.toList() })
            item.up = Qt.binding(() => root.app.showSettings)
        }
    }
    Connections { target: root.app; function onShowSettingsChanged() { if (root.app.showSettings) settingsLater.made() } }
    // Over a panel opened while launch.py was still looking at the file
    AppLater { id: launchLater; under: root.under; file: Qt.resolvedUrl("Launch.qml"); given: () => Object.assign({ c: root.app.look, z: 0.1 }, root.given()) }
    AppLater { id: menuLater; under: root.under; file: Qt.resolvedUrl("FileMenu.qml"); given: () => ({ app: root.app }) }
    AppLater { id: jumpLater; under: root.under; file: Qt.resolvedUrl("PlaceJump.qml"); given: () => ({ c: root.app.look, app: root.app }) }
    AppLater { id: cardLater; under: root.under; file: Qt.resolvedUrl("OpCard.qml"); given: () => ({ c: root.app.look, app: root.app }) }
    AppLater { id: dropLater; under: root.under; file: Qt.resolvedUrl("DropLabel.qml"); given: () => ({ c: root.app.look, app: root.app }) }
}
