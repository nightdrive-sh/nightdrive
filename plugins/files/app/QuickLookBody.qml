import QtQuick
import qs
import qs.kit
import "Format.js" as Format
import "Video.js" as Video

// What the big preview (QuickLook) shows of a file under its title: a picture (a PDF's page, turned with ← →, its
// number in the corner: PdfPages; a video's frame) to zoom into (QuickLookPicture), a sound or a video to play (a sound's cover and AudioPlayer; VideoPlayer where Qt
// Multimedia is, else the video's frame as a picture; both started at once), a text to scroll through, else what it
// is, with what ⏎ does.
Item {
    id: root
    required property QtObject c
    required property var file
    required property var info
    property string failed: ""                // why there is nothing to show
    property bool active: false               // the big preview is open: a sound or video plays only then
    required property string helper           // Files' cli.py, which draws a PDF's other pages
    clip: true

    readonly property bool isAudio: !!info && info.audio === true
    readonly property bool isVideo: !!info && info.video === true && Video.supported(root)
    readonly property bool plays: isAudio || isVideo     // p, ← and → are its (QuickLook)
    readonly property string picture: !info || isAudio || isVideo ? "" : info.image ? Format.imageUrl(info)
        : pdf.picture ? Format.url(pdf.picture) : info.picture ? Format.url(info.picture) : ""
    // A PDF of more than one page: ← → are its (QuickLook)
    readonly property bool turns: pdf.pages > 1 && !!info && !!info.picture
    function turn(d) { return turns && pdf.turn(d) }
    readonly property bool isText: !!info && !picture && info.text !== undefined
    // A picture file that couldn't be read (a broken HEIC, a kind with no reader): said, not an empty preview
    readonly property bool unreadable: !!info && info.image === true && (picture === "" || pictureView.failed)
    // A file in an archive (Archive) isn't on disk to open: c and p take it out
    readonly property string opens: file && file.opens !== undefined ? file.opens : file && file.member !== undefined ? "c, then p in a folder, takes it out" : "⏎ opens it"
    function page(d) { if (isText) textFlick.flick(0, -3000 * d) }
    function toggle() { if (isAudio) player.toggle(); else if (isVideo) video.toggle() }
    function skip(d) { if (isAudio) player.skip(d); else if (isVideo) video.skip(d) }
    // Only while it is still the picked file: ↑ ↓ stop it at once, not when the next one has been read
    readonly property string playPath: active && info && file && file.path === info.path ? info.file || info.path : ""

    QuickLookPicture {
        id: pictureView
        anchors.fill: parent
        source: root.picture
        pixels: root.info && root.info.image && root.info.pixels ? root.info.pixels : null
    }
    PdfPages { id: pdf; info: root.info && root.info.picture ? root.info : null; helper: root.helper }
    // The page's number, in the corner over the picture; why when it couldn't be drawn
    Rectangle {
        visible: root.turns
        anchors.right: parent.right; anchors.bottom: parent.bottom
        width: pageNo.implicitWidth + 20; height: pageNo.implicitHeight + 10
        radius: height / 2
        color: root.c.solid
        border.color: root.c.line
        opacity: 0.92
        Text {
            id: pageNo
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: pdf.failed ? "Page " + pdf.page + " couldn't be drawn" : "Page " + pdf.page + " / " + pdf.pages
            // Faint while its page is still being drawn and the one before is shown
            color: pdf.failed ? root.c.danger : pdf.drawing ? root.c.faint : root.c.dim
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
        }
    }
    Flickable {
        id: textFlick
        visible: root.isText
        anchors.fill: parent
        contentHeight: bigText.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        TouchScroll { view: textFlick }
        Text {
            id: bigText
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            text: root.isText ? root.info.text : ""
            color: root.c.text; font.family: root.c.mono; font.pixelSize: Theme.size.body
        }
    }
    // A sound: its cover (or a note glyph), its name, the player
    Column {
        visible: root.isAudio
        anchors.centerIn: parent
        width: Math.min(560, parent.width * 0.86)
        spacing: 18
        Image {
            id: cover
            autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
            visible: status === Image.Ready
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(320, root.height * 0.45); height: width
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            source: root.isAudio && root.info.picture ? Format.url(root.info.picture) : ""
        }
        Text {
            visible: !cover.visible
            anchors.horizontalCenter: parent.horizontalCenter
            text: Icons.g("music")
            font.family: Icons.family; font.pixelSize: 72
            color: root.c.faint
        }
        AudioPlayer {
            id: player
            width: parent.width
            big: true
            autoplay: true
            c: root.c
            path: root.isAudio ? root.playPath : ""
            duration: root.isAudio && root.info.duration ? root.info.duration : 0
            title: root.file ? root.file.name : ""
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "p plays or pauses  ·  ← → 5 s  ·  " + root.opens
            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
    }
    // A video: as large as it fits, its controls and keys under it
    VideoPlayer {
        id: video
        visible: root.isVideo
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.bottom: videoKeys.top; anchors.bottomMargin: 6
        fill: true
        big: true
        autoplay: true
        c: root.c
        path: root.isVideo ? root.playPath : ""
        poster: root.isVideo && root.info.picture ? Format.url(root.info.picture) : ""
        duration: root.isVideo && root.info.duration ? root.info.duration : 0
    }
    Text {
        id: videoKeys
        visible: root.isVideo
        anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom
        text: "p plays or pauses  ·  ← → 5 s  ·  " + root.opens
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    // A version on its way from the backup (VersionsPanel), or why it didn't come
    AppEmpty {
        visible: !root.info && (root.failed !== "" || !!root.file && root.file.waits !== undefined)
        anchors.centerIn: parent
        c: root.c
        title: root.failed ? "Nothing to show" : root.file && root.file.waits || ""
        text: root.failed || "Space or Esc stops"
        danger: root.failed !== ""
    }
    Column {
        visible: !!root.info && (root.picture === "" || root.unreadable) && !root.isText && !root.isAudio && !root.isVideo
        anchors.centerIn: parent
        spacing: 10
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Icons.g(root.file ? Format.glyph(root.file) : "file")
            font.family: Icons.family; font.pixelSize: 72
            color: root.file && root.file.dir ? root.c.primary : root.c.faint
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            textFormat: Text.PlainText
            text: !root.info ? "" : root.unreadable ? "Can't show this picture" : root.info.dir ? (root.info.items === 0 ? "Empty folder" : root.info.items + (root.info.items === 1 ? " item" : " items"))
                : "Modified " + Regional.format(root.info.modified, "medium")
            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.info && root.info.dir ? "⏎ goes into it" : root.opens
            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
    }
}
