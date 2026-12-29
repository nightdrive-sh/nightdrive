import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io
import Quickshell.Services.Pam

// The lock at startup, and later the session's lock too (hypr/scripts/lock: idle, sleep, ⌃⌘L). With greetd's autologin
// (switch.sh autologin) Hyprland starts straight into the desktop session, and this login screen covers it as an
// ext-session-lock, so the screen changes hands only once at boot (Plymouth → Hyprland). hyprland.lua starts it first;
// once the lock is secure it starts the session (NightdriveLocked), and the login apps after the password
// (NightdriveUnlocked: they may ask the keyring, which the password opens). Both run once per login.
// If this process dies while locked, Hyprland keeps the session locked (the "lockdead" screen) and hypr/scripts/lock,
// which runs it, starts it again: it quits with 0 only after the unlock.
// After the screensaver's idle time (Settings › Screensaver) the lock shows the screensaver of the style chosen there over
// the login view (LockSaver.qml); a key or the mouse brings the prompt back.
// Preview without locking: `nightdrive preview login` (checks the password, Esc closes).
ShellRoot {
    id: root

    readonly property bool preview: Quickshell.env("NIGHTDRIVE_LOCK_PREVIEW") === "1"
    // /etc/pam.d/nightdrive-lock (switch.sh autologin) also opens the keyring; hyprland.lua passes it when it exists, as
    // a missing service would fall back to PAM's "other", which refuses every password
    // A lock later in the session (hypr/scripts/lock): straight to the prompt, the intro is for the boot
    readonly property bool quick: Quickshell.env("NIGHTDRIVE_LOCK_QUICK") === "1"
    // The first lock after the disk's password was asked at this boot and didn't open the session too (hypr/scripts/boot-lock):
    // "asked", or "logo" when the boot splash asked it with this screen's logo
    readonly property string afterDisk: Quickshell.env("NIGHTDRIVE_LOCK_DISK") || ""
    readonly property string prompt: afterDisk !== "" ? "USER PASSWORD?" : "PASSWORD?"
    readonly property string pamService: Quickshell.env("NIGHTDRIVE_LOCK_PAM") || "login"
    // A screensaver never sees the input that would close it while locked, so the lock ends it: once up, and at the
    // unlock for one that started in between (screensaver/start also won't start under the lock)
    readonly property string saverStop: Quickshell.env("HOME") + "/.config/screensaver/stop"

    // The screensaver under the lock: a face once nothing has been typed or moved for the screensaver's
    // time (hypr/scripts/idle saver: minutes, 0 = never), of the style chosen (idle style: saver, rain, clock or random,
    // picked anew each time). hypr/scripts/lock passes NIGHTDRIVE_LOCK_SAVING=<style> when a screensaver was running as
    // the lock came (the idle lock), so the same one goes on without the prompt flashing up.
    // Inhibitors don't keep it away: a video playing behind the lock is nothing to look at.
    // With more screens than one, the face is on the main one, the others black (saverScreen below).
    property int saverMinutes: 10
    property bool saverRead: false
    property string saverChoice: "random"
    readonly property var saverStyles: ["saver", "rain", "clock"]
    readonly property string savingEnv: Quickshell.env("NIGHTDRIVE_LOCK_SAVING") || ""
    // "" until the setting is read: nothing shows rather than a style that is then replaced
    property string saverStyle: saverStyles.includes(savingEnv) ? savingEnv : ""
    function settingRead() {
        // A lock that starts saving with no saver to go on from (nightdrive preview lock-saver): the chosen style
        if (!saverStyles.includes(savingEnv)) pickStyle()
        saverRead = true
    }
    function pickStyle() {
        saverStyle = saverStyles.includes(saverChoice) ? saverChoice
                   : saverStyles[Math.floor(Math.random() * saverStyles.length)]
    }
    // The shared settings' idle.json, as this machine has it (hypr/scripts/ndsettings.py: its own values over the
    // shared ones); none yet or none readable: the defaults
    Process {
        running: true
        command: ["python3", "-I", Quickshell.env("HOME") + "/.config/hypr/scripts/ndsettings.py", "get", "idle"]
        stdout: StdioCollector {
            onStreamFinished: {
                let v = {}
                try { v = JSON.parse(text) || {} } catch (e) {}
                if (Number.isInteger(v.saver) && v.saver >= 0) root.saverMinutes = v.saver
                if (typeof v.style === "string") root.saverChoice = v.style
                root.settingRead()
            }
        }
    }
    property bool saving: savingEnv !== "" && savingEnv !== "0"
    // Not while the password is being checked: the prompt would vanish under its own answer
    function sleep() { if (!busy && saverMinutes > 0 && !saving) { pickStyle(); saving = true } }
    function wake() { saving = false }
    // The pointer goes while the saver shows, as over the screensaver (screensaver/start). Qt's blank cursor shape didn't
    // hide it on the lock surface until the pointer moved, which wakes it. Set again once the lock is up (after the
    // screensaver it ended has brought the pointer back), and at the start, for a lock restarted while it was hidden.
    function pointer(hidden) { Quickshell.execDetached(["hyprctl", "eval", `hl.config({ cursor = { invisible = ${hidden} } })`]) }
    onSavingChanged: { pointer(saving); if (saving) saverMain.running = true }
    // The screen with the face, the others black (#4062): the main one (screensaver/main-screen, as the screensaver's
    // SaverShell.qml), asked anew each time it starts, as screens come and go under a lock. Until the first answer, none
    // on a desk of several screens; with one, at once; a name that is none of them, the first screen.
    property string saverMainName: ""
    property bool saverMainRead: false
    Process {
        id: saverMain
        command: [Quickshell.shellDir + "/../screensaver/main-screen"]
        stdout: StdioCollector { onStreamFinished: { root.saverMainName = text.trim(); root.saverMainRead = true } }
    }
    Timer { interval: 2000; running: root.saving && !root.saverMainRead; onTriggered: root.saverMainRead = true }
    readonly property var saverShown: Quickshell.screens.filter(s => !s.name.startsWith("HEADLESS-AGENT-"))
    readonly property string saverScreen: saverShown.some(s => s.name === saverMainName) ? saverMainName
        : !saverMainRead && saverShown.length > 1 ? "" : saverShown.length ? saverShown[0].name : ""
    Timer { id: pointerAgain; interval: 1000; onTriggered: root.pointer(root.saving) }
    onBusyChanged: if (!busy && idle.item && idle.item.isIdle) sleep()
    // Made once the time is read: an IdleMonitor keeps the timeout it was made with (Quickshell 0.2.1), so one made
    // before the file was read waited the default 10 minutes whatever the setting
    LazyLoader {
        id: idle
        active: root.saverRead && root.saverMinutes > 0
        IdleMonitor {
            timeout: root.saverMinutes * 60     // seconds
            respectInhibitors: false
            onIsIdleChanged: if (isIdle) root.sleep()
        }
    }

    // The screen with the prompt: the focused monitor, where the keyboard goes; the first screen before Hyprland's state has
    // arrived or if it names none of them, so there's always one. By name: monitorFor() gave another object than
    // focusedMonitor, and no screen had the prompt. Not through Quickshell.Hyprland, whose IPC client crashed the lock
    // under Hyprland 0.57 (FocusedScreen.qml).
    // The fallback is never a screen out of sight, a test screen (HEADLESS-AGENT-*) or one made for another computer's
    // window (HEADLESS-CONNECT-*), which may come first in the list (#5393).
    FocusedScreen { id: focused }
    readonly property string promptScreen: {
        const f = focused.name
        if (Quickshell.screens.some(s => s.name === f)) return f
        const desk = Quickshell.screens.filter(s => !/^HEADLESS-(AGENT|CONNECT)-/.test(s.name))
        const seen = desk.length > 0 ? desk : Quickshell.screens
        return seen.length > 0 ? seen[0].name : ""
    }
    property string pending: ""     // typed password, waiting for PAM's prompt
    property bool busy: false
    property string message: ""
    // The startup sound and the logo's intro, once per lock: not again from a surface made for a screen that came back
    // (LoginView.introStartedAt, #3729)
    property real introStartedAt: 0

    function submit(pw) {
        if (busy || fingerAuth.opening) return
        busy = true; message = ""; pending = pw
        if (!pam.start()) fail("Can't check the password")
    }
    function fail(msg) { busy = false; pending = ""; message = msg }
    // logind's LockedHint, as GNOME and KDE set it: the signal bus's lock and unlock come from it
    // (config/signals/sensors/logind.py, #3753). A relock sets true again, which logind takes as no change.
    function lockedHint(on) {
        Quickshell.execDetached(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                                 "org.freedesktop.login1.Session", "SetLockedHint", "b", on ? "true" : "false"])
    }
    property bool unlocked: false
    function unlock() {
        if (unlocked) return    // the password and a finger at the same moment
        unlocked = true
        if (preview) { root.endPreview(); return }
        // From here this process is no lock (hypr/scripts/locks.sh): a lock asked for before it quits locks again
        console.info("nightdrive-lock: unlocked")
        lock.locked = false
        pointer(false)
        Quickshell.execDetached([root.saverStop])
        Quickshell.execDetached(["hyprctl", "eval", "NightdriveCornersHidden(false)"])
        Quickshell.execDetached(["hyprctl", "eval", "NightdriveUnlocked()"])
        root.lockedHint(false)
        quit.start()
    }

    PamContext {
        id: pam
        config: root.pamService
        onPamMessage: if (responseRequired) { respond(root.pending); root.pending = "" }
        onCompleted: result => {
            if (result === PamResult.Success) root.unlock()
            else root.fail(result === PamResult.MaxTries ? "Too many tries" : "Wrong password")
        }
        onError: error => root.fail("Can't check the password")
    }

    // A finger opens the lock too, where the reader has one enrolled (Touch ID on Aurora). Not at the first lock of an
    // autologin start, whose password opens the keyring, and not under the screensaver, where nothing says so.
    // Nor before the lock is secure: an unlock then would leave Hyprland with a lock half made.
    FingerAuth {
        id: fingerAuth
        wanted: !root.unlocked && !root.saving && (root.preview || lock.secure)
        onMatched: {
            pam.abort()
            // Touching the reader is no input to Hyprland and hypridle, which would leave the screen off or dimmed
            if (!root.preview) {
                Quickshell.execDetached(["hyprctl", "dispatch", 'hl.dsp.dpms({action = "on"})'])
                Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/brightness", "screen", "undim"])
            }
        }
        onOpened: root.unlock()
        onMissed: last => {
            if (root.busy) return
            root.message = ""   // the same line again is an error of its own, with its sound
            root.message = last ? "Too many tries, type the password" : "Not recognised, try again"
        }
    }

    // Exits once the compositor has had the unlock
    Timer { id: quit; interval: 1000; onTriggered: Qt.quit() }

    WlSessionLock {
        id: lock
        locked: !root.preview
        // NightdriveLocked starts the session once, at boot; a later lock only hides the corners
        onSecureChanged: if (secure) {
            // hypr/scripts/lock --replace waits for this line (in this process's log) before it closes the lock it
            // replaces: secure means Hyprland has a surface from this one on every screen
            console.info("nightdrive-lock: secure")
            Quickshell.execDetached([root.saverStop])
            pointerAgain.start()
            Quickshell.execDetached(["hyprctl", "eval", "NightdriveCornersHidden(true)"])
            Quickshell.execDetached(["hyprctl", "eval", "NightdriveLocked()"])
            root.lockedHint(true)
        }

        WlSessionLockSurface {
            id: surface
            color: "#1a1b26"
            LoginView {
                anchors.fill: parent
                visible: !root.saving
                main: surface.screen !== null && surface.screen.name === root.promptScreen
                intro: !root.quick
                logoReady: root.afterDisk === "logo"
                prompt: root.prompt
                introStartedAt: root.introStartedAt
                onIntroStarted: root.introStartedAt = Date.now()
                busy: root.busy
                message: root.message
                finger: fingerAuth.ready || fingerAuth.opening ? fingerAuth.name : ""
                fingerMatched: fingerAuth.opening
                fingerOpenMs: fingerAuth.openMs
                fingerMisses: fingerAuth.misses
                errorCommand: [Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "event", "error"]
                onTyping: root.message = ""
                onSubmitted: password => root.submit(password)
            }
            LockSaver {
                anchors.fill: parent; visible: root.saving; style: root.saverStyle; onWoke: root.wake()
                face: surface.screen !== null && surface.screen.name === root.saverScreen
            }
        }
    }

    // Preview: the same view in a window of its own, nothing locked; the screen's rounded corners go while it shows, as
    // under the real lock (hyprland.lua)
    function endPreview() {
        Quickshell.execDetached(["hyprctl", "eval", "NightdriveCornersHidden(false)"])
        pointer(false)
        Qt.quit()
    }
    Component.onCompleted: {
        pointer(saving)
        if (saving) saverMain.running = true   // a lock that starts saving (from a screensaver, or a preview)
        if (preview) Quickshell.execDetached(["hyprctl", "eval", "NightdriveCornersHidden(true)"])
    }
    LazyLoader {
        active: root.preview
        PanelWindow {
            anchors { top: true; bottom: true; left: true; right: true }
            color: "#1a1b26"
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
            LoginView {
                anchors.fill: parent
                visible: !root.saving
                logoReady: root.afterDisk === "logo"
                prompt: root.prompt
                busy: root.busy
                message: root.message
                finger: fingerAuth.ready || fingerAuth.opening ? fingerAuth.name : ""
                fingerMatched: fingerAuth.opening
                fingerOpenMs: fingerAuth.openMs
                fingerMisses: fingerAuth.misses
                onTyping: root.message = ""
                onSubmitted: password => root.submit(password)
                onEscapePressed: root.endPreview()
            }
            // One window, on one screen: its face always shows
            LockSaver { anchors.fill: parent; visible: root.saving; style: root.saverStyle; onWoke: root.wake() }
        }
    }
}
