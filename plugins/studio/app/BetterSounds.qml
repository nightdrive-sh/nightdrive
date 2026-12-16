import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The offer of better recorded instruments (#5290): GeneralUser GS, downloaded only when the user clicks, into Studio's
// SoundFont folder (job: the picker's one SoundfontDownload, whatever view shows it). Shown while the engine plays the
// system's SoundFont (FluidR3) or none; one the user chose (Studio's folder, STUDIO_SOUNDFONT) is theirs, and no
// offer comes.
ColumnLayout {
    id: offer
    objectName: "betterSounds"
    required property QtObject c
    required property QtObject engine
    required property QtObject job
    // Its size in words, as soundfont_get.py's FILES add up
    readonly property string size: "31 MB"

    visible: engine !== null && engine.ready && !engine.soundfontOwn
    spacing: 6

    function start() { job.start() }

    Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: offer.job.busy ? "Downloading GeneralUser GS… " + Math.round(offer.job.got * 100) + " %"
            : offer.job.error || "Better recorded instruments: GeneralUser GS, free for any music you make."
        font.family: offer.c.font; font.pixelSize: Theme.size.small
        color: offer.job.error && !offer.job.busy ? offer.c.danger : offer.c.dim
    }
    AppProgress {
        visible: offer.job.busy
        Layout.fillWidth: true
        c: offer.c
        value: offer.job.got
    }
    AppButton {
        visible: !offer.job.busy
        c: offer.c
        glyph: "download"
        label: (offer.job.error ? "Try again: " : "Download ") + offer.size
        tip: "Downloads GeneralUser GS into Studio's SoundFont folder, and the song plays on with it"
        tipAlign: "left"
        onClicked: offer.start()
    }
}
