.pragma library

// Whether this machine can play a video in Files' previews (#3430): they play it with Qt Multimedia (VideoSurface.qml),
// a Qt module of its own (Fedora's qt6-qtmultimedia, Files' plugin.conf packages) that Quickshell loads from the
// system's Qt. Asked once by compiling an import of it: a missing one throws here, quietly, where loading
// VideoSurface.qml would put a QML error in the log on every video. Without it the previews show the video's frame, as
// before. Kept for the process (Qt's type loader remembers a failed import anyway): a Files open while the package is
// installed (nightdrive update) plays videos once its windows are closed and it starts again.
let known = null
function supported(parent) {
    if (known === null) {
        try {
            Qt.createQmlObject("import QtQml\nimport QtMultimedia\nQtObject {}", parent, "VideoProbe").destroy()
            known = true
        } catch (e) {
            known = false
        }
    }
    return known
}
