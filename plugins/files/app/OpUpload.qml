import QtQuick
import "Pace.js" as Pace

// A network drive's uploads under way (Uploads), shown as a copy is (OpRun: the same title, status, value …). A copy into
// such a drive is done when it is on this disk, in rclone's cache, and goes up in the background, which can take hours.
// The number is the drive's whole queue, other copies' and apps' files with it, so there is nothing of one copy to stop.
QtObject {
    property string drive
    property string path
    property int left: 0
    property int failed: 0
    property int peak: 0                  // the most there have been: what the bar is measured against
    property int looks: 0                 // how many looks in a row found some
    property int none: 0                  // and how many none
    property bool shown: false
    readonly property bool stoppable: false
    readonly property bool busy: false
    readonly property real value: peak ? 1 - left / peak : 0
    readonly property string title: "Uploading to " + drive
    readonly property string status: Pace.files(left) + " left" + (failed ? " · " + failed + " failed" : "")
    readonly property var details: []
    readonly property string note: "Copied to this disk, and going up to the drive in the background, also with Files closed. "
                                   + "The number is all that waits for the drive, not only this copy."
}
