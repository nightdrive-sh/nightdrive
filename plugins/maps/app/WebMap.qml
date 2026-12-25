import QtQuick
import QtWebEngine
import qs

// The map itself: MapLibre GL JS (web/) in a WebEngineView. Loaded by MapView only where Quickshell can make one (the
// pragma in shell.qml), as this import fails without QtWebEngine. It shows its own page and no other, asks for nothing,
// and has a profile of its own: only the tiles' cache, no cookies.
WebEngineView {
    id: web
    signal said(var what)

    function run(name, ...args) { runJavaScript("maps." + name + "(" + args.map(a => JSON.stringify(a)).join(",") + ")") }

    // Not as bindings: the profile is null until its prototype is complete, and a null one crashes the view. It is null
    // too while another has its folder: after a reload of the app's files, until the window before is gone
    readonly property url page: Qt.resolvedUrl("web/index.html")
    property int tries: 0
    function begin() {
        const own = kept.createObject(web), store = own.instance()
        if (store) { profile = store; url = page; return }
        own.destroy()
        // Never had (a second Maps, `maps` beside a Try): without a cache of its own rather than no map
        if (++tries < 20) soon.restart(); else url = page
    }
    Component.onCompleted: begin()
    Timer { id: soon; interval: 150; onTriggered: web.begin() }
    // A cache on the disk: a place seen before opens at once
    Component {
        id: kept
        WebEngineProfilePrototype {
            storageName: "nightdrive-maps"
            httpCacheType: WebEngineProfile.DiskHttpCache
            httpCacheMaximumSize: 256 * 1024 * 1024
            persistentCookiesPolicy: WebEngineProfile.NoPersistentCookies
        }
    }
    backgroundColor: "transparent"      // MapView.qml's ground, not a white flash, till the map is drawn
    settings.localContentCanAccessRemoteUrls: true      // the page is a file; its CSP lets it reach only the tiles
    settings.localContentCanAccessFileUrls: true        // its own modules and the worker
    settings.focusOnNavigationEnabled: false
    settings.showScrollBars: false

    onJavaScriptConsoleMessage: (level, message, line, source) => {
        if (message.startsWith("@maps ")) {
            try { web.said(JSON.parse(message.slice(6))) } catch (e) { console.warn("Maps: " + message) }
        } else if (level === WebEngineView.ErrorMessageLevel) console.warn("Maps' page: " + message + " (" + source.replace(/.*\//, "") + ":" + line + ")")
    }
    onNavigationRequested: r => { if (r.url.toString() !== web.page.toString()) r.reject() }
    onNewWindowRequested: r => {}
    onContextMenuRequested: r => r.accepted = true
    onPermissionRequested: p => p.deny()
    // The window out of sight (another workspace, the lock screen): QtWebEngine (6.11.3) then frees the texture its last
    // picture is in, takes a new one only with the page's next picture, and a map at rest draws none: it came back black
    // (#5990). So the page draws one more as the window goes, which waits, and is there in the first frame on return
    Connections {
        target: web.Window.window
        function onSceneGraphAboutToStop() { web.runJavaScript("window.maps && maps.again()") }
    }
    // Its process gone (a GPU driver's crash, no memory): the page again, a moment later so that a crash at each start
    // doesn't spin
    onRenderProcessTerminated: (status, code) => { console.warn("Maps: the map's process ended (" + code + ")"); again.restart() }
    Timer { id: again; interval: 1000; onTriggered: web.reload() }
}
