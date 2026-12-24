pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Notifications
import Quickshell.Wayland
import qs.kit
import qs.prefs
import "NotifGroups.js" as Groups
import "NotifSame.js" as Same
import "NotifKeep.js" as Keep
import "WebappClass.js" as WebappClass

// Notification server (org.freedesktop.Notifications; replaced mako on 14.10.2026). NotificationPopups.qml draws the popups,
// NotificationsMenu.qml the history. The app's icon comes from its .desktop file, so every notification shows one.
// Like mako's ignore-timeout: every popup goes after `timeout` whatever the app asks (Chromium and nm-applet ask for never).
// Priority (#1982): a pinned one (urgency critical, or hint x-nightdrive-pin: `-h boolean:x-nightdrive-pin:true`, Claude's
// permission requests, or a Bluetooth pairing to confirm: asks()) stays until answered or dismissed and gets through do not disturb, without a sound; a low one
// goes only to the history, without a popup. Do not disturb hides the other popups, the history keeps them.
// The rest stack by app, newest on top (NotifGroups.js, NotificationStack.qml); a sender can keep its own stack apart
// with hint x-nightdrive-group (`-h string:x-nightdrive-group:sessions`: Claude's sessions, apart from its changes).
// Under the login screen at an autologin start (greeter/lock.qml) they're quiet and wait: their popups show after the
// password, and they never chime.
// A new notification plays a sound (hypr/scripts/sounds; Settings › Notifications): regular or urgent by its urgency,
// none for low ones, in do not disturb, for an update of one already shown, when its app is the focused window (you are
// looking at it), or when the same app chimed under `soundGap` ago (a burst of messages chimes once).
// The history keeps what still matters (stale rows are noise that buries the rest):
// - Replaced: a notification with the same stack tag as an earlier one from its app (hints x-dunst-stack-tag or
//   x-canonical-private-synchronous: `notify-send -h string:x-dunst-stack-tag:NAME`) takes its place without a sound,
//   and one with the same text (and picture) as an earlier one moves that row to the top instead of adding a second.
// - Withdrawn: a notification stays open after its popup goes, so its app can still close it (a chat read on the phone,
//   a reminder whose meeting began), and then its row goes too. Not when the app has no window left: apps close their
//   notifications when they quit, and those rows stay.
// - Expired: hint x-nightdrive-expires (int, seconds: `-h int:x-nightdrive-expires:3600`) removes the row that long after.
// - Transient (`notify-send -e`, "Copied" and the like): only the popup, never a row.
// Each one also goes to the signal bus as notification.received (docs/signals.md, #3769), for rules ("when Slack mentions
// Nightdrive → alarm"): not the bus's own (hint x-nightdrive-src, its rules' and alarms' notifications: no loop), and
// not one handed over again with the same text (a reload, a replacement that changed nothing).
//   qs ipc call notifications toggleDnd     → "true" when do not disturb is now on (hypr/scripts/dnd, F6)
//   qs ipc call notifications dismissAll | clear | count | rows | removeTag APP TAG   (nightdrive notifications)
Singleton {
    id: s

    // ms a popup stays (hover keeps it): launcher › Settings › Notifications › Show for
    NotifTime { id: showFor }
    readonly property int timeout: showFor.seconds * 1000
    readonly property int maxHistory: 50
    readonly property int maxPopups: 6        // on screen: pinned ones and stacks
    readonly property int maxStack: 5         // cards in a stack; the older ones are in the history
    readonly property int soundGap: 2000      // ms: an app's notifications closer together than this chime once

    property var popups: []                   // [{ uid, n (Notification), entry (history row) }], newest first
    property var history: []                  // [{ uid, app, summary, body, icon, image, preview, entry, time, tag, expires }], newest first
    property var live: ({})                   // uid → its Notification, while it's open (popup shown or not); replaced, not
                                              // changed in place, so the menu sees a pinned one close
    property var shownAtReload: []            // uids that had a popup when Quickshell reloaded
    // Do not disturb outlives a restart (every nightdrive update restarts the desktop, #4758): kept in a file of its own,
    // not notifications.json, which Settings sync carries to the other computers (docs/sync.md). Read before the bus
    // connects (blockLoading), so the first word to it is the kept state, never an "off" from the default.
    readonly property string dndFile: Quickshell.env("HOME") + "/.local/state/nightdrive/dnd"
    property bool dnd: false
    FileView { id: dndView; path: s.dndFile; blockLoading: true; printErrors: false; atomicWrites: true }
    // The kept state isn't news: the bus hears it only if it says otherwise (bus.onMessage), else a rule "when Do Not
    // Disturb turns on" would fire at every restart
    property bool dndKnown: false
    Component.onCompleted: { dnd = dndView.text().trim() === "on"; dndKnown = true }
    property double now: Date.now()           // for "2 min ago": updated every 30 s
    // The notification menu is open (NotificationsMenu.qml): the popups go (the menu lists them) and new ones skip the
    // popup, they show up in the menu's list
    // A pinned one (critical, a permission request) stays until answered or dismissed (#4758): the menu hides it only
    // while it is open, and one arriving meanwhile waits too; both pop up again when it closes
    property bool menuOpen: false
    property var menuHid: []                  // uids of pinned popups the menu hid
    onMenuOpenChanged: {
        if (menuOpen) {
            risky(riskMenu)
            menuHid = menuHid.concat(popups.filter(p => p.entry.pinned).map(p => p.uid))
            dismissAll()
            return
        }
        const back = menuHid
        menuHid = []
        // oldest first, so the newest ends on top; one answered or forgotten meanwhile isn't open or has no row
        for (const h of history.slice().reverse())
            if (back.indexOf(h.uid) >= 0 && live[h.uid]) pop({ uid: h.uid, n: live[h.uid], entry: h })
    }

    // The session is under the login screen: hyprland.lua has started it (nightdrive-session-started) but not yet the
    // login apps (nightdrive-apps-started, after the password). Checked again every half second while it lasts; true
    // until the first check, so nothing chimes in the moment before it.
    property bool locked: true
    property var held: []                     // popups waiting for the password: [{ uid, n, entry }], oldest first
    Process {
        id: lockCheck
        running: true
        command: ["sh", "-c", 'r=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}; [ -e "$r/nightdrive-session-started" ] && [ ! -e "$r/nightdrive-apps-started" ]']
        onExited: code => { s.locked = code === 0; if (s.locked) lockPoll.start() }
    }
    Timer { id: lockPoll; interval: 500; onTriggered: lockCheck.running = true }
    onLockedChanged: if (!locked) {
        const waiting = held
        held = []
        for (const p of waiting) pop(p)
    }

    // The list outlives a crash and a restart too (#5950; every nightdrive update restarts the desktop): each change goes
    // to a file in the runtime dir, which is memory, the user's own and gone at logout, as messages' texts shouldn't
    // reach the disk. The rows come back without popups, sounds or signals, and without the app's buttons: the server
    // that knew them is gone.
    // A row can be what crashes the bar, as it is read back or as the menu draws it. So the file says while that is under
    // way (persist.risk), and a start after a crash that finds the mark begins empty: else each start or each opening of
    // the menu crashed again, and the third time leaves the bar off (hypr/scripts/desktop-shell).
    readonly property string session: Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE") || ""
    readonly property int riskStart: 10000    // ms after a crash
    readonly property int riskMenu: 5000      // ms after the menu opens
    FileView {
        id: keepView
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/nightdrive/notifications.json"
        // Written at once: the mark has to be there before the crash it is for
        blockLoading: true; blockWrites: true; printErrors: false; atomicWrites: true
    }
    // Not before the file is read (begun): the list's own first [] is a change too, and it emptied the file
    function keep() { if (persist.begun) keepView.setText(Keep.pack(session, history, persist.risk)) }
    function risky(ms) { persist.risk = true; riskTimer.interval = ms; riskTimer.restart(); keep() }
    Timer { id: riskTimer; onTriggered: { persist.risk = false; s.keep() } }
    function restore() {
        const crashed = !!Quickshell.env("NIGHTDRIVE_QS_CRASHED")
        const rows = Keep.unpack(keepView.text(), session, Date.now(), crashed)
        persist.uid = Math.max(persist.uid, Keep.lastUid(rows))
        persist.begun = true
        if (crashed) risky(riskStart)
        history = rows
    }

    // Survive Quickshell's reload on save, with the notifications still open. The history goes over as JSON
    // text: a JS array can't move to the reloaded config's engine ("JSValue can't be reassigned"), it came back undefined.
    PersistentProperties {
        id: persist
        reloadableId: "notifs"
        property string historyJson: "[]"
        property int uid: 0
        property bool risk: false             // see restore()
        property bool begun: false            // false only as Quickshell starts: then the list is the file's
        // The server hands the open notifications over again after a reload: only these get their popup back
        property string shownJson: "[]"
        onLoaded: {
            // With a list already it is a reload from a Notifs.qml that had no begun yet (an update's)
            if (!begun && historyJson === "[]") { s.restore(); return }
            begun = true
            if (risk) s.risky(s.riskStart)
            try { s.history = JSON.parse(historyJson) } catch (e) { s.history = [] }
            try { s.shownAtReload = JSON.parse(shownJson) } catch (e) { s.shownAtReload = [] }
        }
    }
    onPopupsChanged: persist.shownJson = JSON.stringify(popups.map(p => p.uid))
    onHistoryChanged: {
        persist.historyJson = JSON.stringify(history)
        keep()
        // A row that went (×, Clear, pushed out, replaced, expired) closes its notification: the app may stop waiting on it
        // (over a copy: each expire() closes one, and closed() replaces `live` while this goes on)
        const open = Object.entries(live)
        for (const [u, n] of open)
            if (n && typeof n.expire === "function" && !n.transient && !history.some(h => String(h.uid) === u)) n.expire()
    }
    Timer {
        interval: 30000; repeat: true; running: true
        onTriggered: {
            s.now = Date.now()
            if (s.history.some(h => h.expires && h.expires <= s.now)) s.history = s.history.filter(h => !h.expires || h.expires > s.now)
        }
    }

    // "now", "5 min", "2 h", then when as the apps' lists say it, the region's way (Settings › Region): the time today
    // (14:30, 2:30 PM in the US), Yesterday, the weekday this week, then the day
    function ago(t) {
        const m = Math.floor((now - t) / 60000)
        if (m < 1) return "now"
        if (m < 60) return m + " min"
        if (m < 6 * 60) return Math.floor(m / 60) + " h"
        return Regional.relative(new Date(t))
    }

    // Icons for names the icon theme doesn't have (blueman's headphones), recoloured by hypr/scripts/theme
    readonly property string ownIcons: Quickshell.env("HOME") + "/.cache/nightdrive/notify-icons/32x32/devices/"
    readonly property var ownIconNames: ["audio-headphones", "audio-headset"]
    function iconPath(name) {
        if (!name) return ""
        if (name.startsWith("lucide:")) return name   // a Lucide glyph (NotificationCard.qml draws it from the font)
        if (name.startsWith("/")) return "file://" + name
        if (name.indexOf("://") > 0) return name
        if (ownIconNames.indexOf(name) >= 0) return "file://" + ownIcons + name + ".svg"
        return Quickshell.iconPath(name, true)
    }
    // The app's .desktop entry: the desktop-entry hint, else by the app's name ("Firefox" → org.mozilla.firefox,
    // "Telegram Desktop" → org.telegram.desktop). DesktopEntries.heuristicLookup finds neither of those.
    function desktopEntry(n) {
        const all = DesktopEntries.applications.values
        const id = e => (e.id || "").replace(/\.desktop$/, "").toLowerCase()
        if (n.desktopEntry) {
            const want = n.desktopEntry.replace(/\.desktop$/, "").toLowerCase()
            const hit = all.find(e => id(e) === want)
            if (hit) return hit
        }
        const a = (n.appName || "").trim().toLowerCase()
        if (a === "") return null
        const dotted = a.replace(/\s+/g, ".")
        const first = a.split(/\s+/)[0]
        // An entry named after the app plus a suffix, only when it is the one such entry: "Webapp" would otherwise
        // borrow the first webapp-*.desktop's icon (webapp-youtube), and any generic name an unrelated app's
        const prefixed = all.filter(e => id(e).startsWith(a + "-"))
        return all.find(e => id(e) === a || id(e).split(".").pop() === a || (e.name || "").toLowerCase() === a
                             || (e.startupClass || "").toLowerCase() === a)
            || all.find(e => id(e).endsWith("." + dotted) || (e.name || "").toLowerCase() === first)
            || (prefixed.length === 1 ? prefixed[0] : null)   // blueman → blueman-manager
    }

    function remove(uid) {
        popups = popups.filter(p => p.uid !== uid)
        held = held.filter(p => p.uid !== uid)
    }
    // A popup on top (or, under the login screen, after the password)
    function pop(p) {
        if (locked) { held = held.filter(h => h.uid !== p.uid).concat([p]); return }
        if (menuOpen && p.entry.pinned && !p.entry.low) { menuHid = menuHid.filter(u => u !== p.uid).concat([p.uid]); return }
        if ((dnd && !p.entry.pinned) || menuOpen || p.entry.low) { if (p.n.transient) p.n.expire(); return }
        const all = [p].concat(popups.filter(q => q.uid !== p.uid))
        // Too many: the oldest go (into the history only), never a pinned one
        popups = Groups.trim(all, maxPopups, maxStack)
        for (const q of all) if (popups.indexOf(q) < 0 && q.n.transient) q.n.expire()
    }
    // The popup goes; the notification stays open for the history unless it's transient
    function hide(uid) {
        const p = popups.find(p => p.uid === uid)
        remove(uid)
        if (p && p.n && p.n.transient) p.n.expire()
    }

    // The app closed its notification: the row goes after `withdrawWait` if the app still has a window (it withdrew it),
    // stays if not (it quit). The window may close a moment after the notifications do.
    readonly property int withdrawWait: 1500
    property var withdrawn: []                // [uid]
    function closed(uid, reason) {
        const l = Object.assign({}, live)
        delete l[uid]
        live = l
        remove(uid)
        if (reason !== NotificationCloseReason.CloseRequested) return
        withdrawn = withdrawn.concat([uid])
        withdrawTimer.restart()
    }
    Timer {
        id: withdrawTimer
        interval: s.withdrawWait
        onTriggered: {
            const gone = s.withdrawn
            s.withdrawn = []
            const keep = s.history.filter(h => gone.indexOf(h.uid) < 0 || !s.appRunning(h))
            if (keep.length !== s.history.length) s.history = keep
        }
    }

    // Chromium sends every site's notification as its own (app name Chromium, desktop entry chromium-browser, its logo as
    // the app icon) and puts the site's address first in the body: "app.slack.com\n\nNew message". That address is all
    // that tells the webapps apart: Quickshell doesn't give the sender's process, whose --user-data-dir would. The other
    // browsers webapps open in (scripts/webapp-browser) send theirs the same way.
    function chromium(n) { return /^(chromium|brave|google-chrome|microsoft-edge|vivaldi)/i.test(n.desktopEntry || "") }
    function site(n) {
        if (!chromium(n)) return ""
        const m = (n.body || "").match(/^([^\s\/]+)\n\n/)
        return m ? m[1] : ""
    }
    // The buttons a card shows. Not "default" (the click on the card is that), nor Chromium's own Settings on every site's
    // notification: its notification permissions page, beside a site's own buttons (Salli, Kiellä) only noise.
    // Waits for an answer as Claude's permission requests do, so it is pinned (Needs you): blueman's Bluetooth agent
    // asking to confirm a pairing (Confirm / Deny), which it sends as a normal one that never expires. A mouse being
    // paired is often the only one: ⌘Esc starts on it (#5391). Not its service requests (Accept / Always accept): it
    // doesn't close those when BlueZ gives up on them, and a pinned one would then stay for good
    function asks(n) {
        return n.appName === "blueman" && n.actions.some(a => a.identifier === "confirm")
    }
    function buttons(n) {
        return n.actions.filter(a => a.identifier !== "default" && !(a.identifier === "settings" && chromium(n)))
    }
    // The text without the site's line when a webapp's name says it already; a browser tab's keeps it (which site)
    function bodyOf(n) {
        return webapp(n) ? n.body.slice(site(n).length + 2) : n.body
    }
    // The webapp whose site sent it (webapp-add: Exec=<browser> … --app=https://<site>/…)
    function webapp(n) {
        const host = site(n).toLowerCase().replace(/^www\./, "")
        if (!host) return null
        return DesktopEntries.applications.values.find(e => {
            const m = (e.execString || "").match(/--app=[a-z]+:\/\/([^\/\s?#]+)/i)
            return !!m && m[1].toLowerCase().replace(/^www\./, "") === host
        }) || null
    }

    // The app a notification is about, where the sender's own name would mislead. A webapp's: its name, icon and window
    // (the site's line leaves the text; a site without a webapp, a browser tab, stays Chromium's).
    // nm-applet calls itself "NetworkManager Applet" and sends a signal-strength picture: shown as Wi-Fi with its glyph, or
    // as Network when it isn't about Wi-Fi (a cable, VPN; untested so far)
    function relabel(row, n) {
        const web = webapp(n)
        if (web) {
            row.app = web.name
            row.icon = web.icon || row.icon
            row.entry = web.id
            row.wmclass = web.startupClass
            row.body = bodyOf(n)      // rawBody keeps the whole: Same.same compares that
            return
        }
        if (!/^(networkmanager applet|nm-applet)$/i.test(n.appName || "")) return
        const wifi = /wireless|signal|wifi/i.test(n.appIcon || "") || /wi-?fi/i.test(n.summary + " " + n.body)
        row.app = wifi ? "Wi-Fi" : "Network"
        row.icon = "lucide:" + (wifi ? (/disconnect/i.test(n.summary) ? "wifi-off" : "wifi") : "network")
    }

    property var lastChime: ({})              // app → time of its last sound
    // The focused window belongs to the notification's app: its class is the app's name, (the last part of) its desktop id
    // (firefox ↔ org.mozilla.firefox, Slack ↔ com.slack.Slack) or its StartupWMClass (webapps: chrome-<site>-Default)
    function isApp(appId, row) {
        const cls = (appId || "").toLowerCase()
        if (cls === "") return false
        const id = (row.entry || "").replace(/\.desktop$/, "").toLowerCase()
        return cls === (row.app || "").toLowerCase() || (id !== "" && (cls === id || cls === id.split(".").pop()))
            || WebappClass.plain(cls) === WebappClass.plain(row.wmclass)
    }
    function appFocused(row) {
        const t = ToplevelManager.activeToplevel
        return !!t && t.activated && isApp(t.appId, row)
    }
    function appRunning(row) { return ToplevelManager.toplevels.values.some(t => isApp(t.appId, row)) }
    // Through the socket, not a process per notification (the bus's budget); without the bus it is simply not sent
    // The dnd state (#3759), whoever changed it (F6, the menu, Claude). Once through to the bus (a reload, the bus
    // started after Quickshell) it asks what the bus has and tells only when that differs: the same value again
    // would set off a rule "when Do Not Disturb turns off" at every reload.
    SignalSocket {
        id: bus
        watching: false
        onReady: send({ op: "state", patterns: ["dnd"] })
        onMessage: msg => {
            if (!msg.ok || !Array.isArray(msg.signals)) return
            const had = msg.signals.find(m => m.t === "dnd")
            if (!had || !had.data || had.data.on !== s.dnd) s.tellDnd()
        }
    }
    onDndChanged: {
        if (!dndKnown) return
        if ((dndView.text().trim() === "on") !== dnd) dndView.setText(dnd ? "on\n" : "off\n")
        tellDnd()
    }
    function tellDnd() { bus.send({ op: "emit", msg: { t: "dnd", kind: "state", src: "notifications", data: { on: s.dnd } } }) }
    readonly property int signalText: 2000    // characters of a body on the bus: a signal is a small fact
    function announce(row, n, hints) {
        if (hints["x-nightdrive-src"]) return
        const urgency = n.urgency === NotificationUrgency.Critical ? "critical" : n.urgency === NotificationUrgency.Low ? "low" : "normal"
        bus.send({ op: "emit", msg: { t: "notification.received", kind: "event", src: "notifications",
                   data: { app: row.app, summary: String(row.summary || "").slice(0, 500),
                           body: String(row.body || "").slice(0, s.signalText), urgency: urgency } } })
    }

    function chime(row, n) {
        // suppress-sound: the standard hint for a sender that plays its own sound
        if (n.urgency === NotificationUrgency.Low || appFocused(row) || (n.hints || {})["suppress-sound"]) return
        const key = row.app || row.entry
        const now = Date.now()
        if (now - (lastChime[key] || 0) < soundGap) return
        lastChime[key] = now
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "play", row.critical ? "urgent" : "regular"])
    }

    NotificationServer {
        keepOnReload: true
        actionsSupported: true
        imageSupported: true
        bodyMarkupSupported: false
        persistenceSupported: true
        onNotification: n => {
            // A replacement (same id) updates the Notification already open: move it to the top as new
            const oldUid = Object.keys(s.live).find(u => s.live[u] === n)
            const old = oldUid !== undefined
            const hints = n.hints || {}
            const e = s.desktopEntry(n)
            // Quickshell hands an icon name sent as the notification's picture as image://icon/<name>: a name we look up
            // ourselves (the icon provider draws a checkerboard for one the theme doesn't have)
            const named = n.image.startsWith("image://icon/") ? n.image.slice(13) : ""
            // The app's icon as a name (AppIcon finds it even when the app was installed after Quickshell started), or
            // an icon named like the app (blueman)
            const lower = (n.appName || "").toLowerCase()
            const appIcon = (e && e.icon) || (lower && Quickshell.iconPath(lower, true) ? lower : "")
            const own = s.iconPath(n.appIcon || named)
            // The same notification again: a replacement, or one still shown when Quickshell reloaded (the server keeps
            // it and hands it over again). Its history row is updated, not added twice.
            const prev = s.history.find(h => h.nid === n.id)
            const same = Same.same(prev, n, s.bodyOf(n))
            const row = {
                uid: old ? Number(oldUid) : prev ? prev.uid : ++persist.uid,
                nid: n.id,
                app: n.appName || (e ? e.name : ""),
                summary: n.summary, body: n.body, rawBody: n.body,
                // The app's icon; the notification's own picture (an avatar, a cover) goes to the right, and so does
                // a device icon (blueman's headphones). Any other app_icon is the app's own icon again: shown once.
                // A Lucide glyph asked for by name (lucide:<name>) wins over an icon named like the app ("Battery")
                // Claude is always Lucide's bot, never its vendor logo: not a file a sender passes, nor a "claude" icon
                // an installed app (Claude Desktop) or icon theme brings (#3888)
                icon: lower === "claude" ? "lucide:bot" : own.startsWith("lucide:") ? own : appIcon || own,
                image: lower === "claude" ? "" : (n.image && !named ? n.image : "") || (appIcon && s.ownIconNames.indexOf(n.appIcon || named) >= 0 ? own : ""),
                // A picture to show under the text, not as a square (screenshots: hypr/scripts/screenshot; a photo
                // Ferry received: the standard transfer.complete)
                preview: !!n.image && !named && (hints.category === "x-nightdrive.preview" || hints.category === "transfer.complete"),
                // Only an app the launcher lists: a click starts it when it has no window (hypr/scripts/focus-app), and
                // the desktop-entry hint is the sender's word, so it mustn't name a hidden entry (a handler, a helper)
                entry: e && !e.noDisplay ? e.id : "",
                wmclass: e ? e.startupClass : "",
                time: same ? prev.time : Date.now(),
                critical: n.urgency === NotificationUrgency.Critical,
                pinned: n.urgency === NotificationUrgency.Critical || hints["x-nightdrive-pin"] === true || s.asks(n),
                low: n.urgency === NotificationUrgency.Low,
                // A level to show as a meter under the text, 0–100 (hint value: `-h int:value:N`; -1 = none)
                value: typeof hints.value === "number" ? Math.max(0, Math.min(100, hints.value)) : -1,
                tag: "",
                expires: hints["x-nightdrive-expires"] > 0 ? Date.now() + hints["x-nightdrive-expires"] * 1000 : 0,
                // What the card's Later keeps in a quick task (#4490): the click's command and the signal that says it
                // was dealt with, which only the sender knew (config/signals/actions.py's hints). One with a Later of
                // its own (Tasks' due: an hour on) gets none from here
                open: s.hinted(hints["x-nightdrive-open"], []),
                clear: s.hinted(hints["x-nightdrive-clear"], {}),
                glyph: String(hints["x-nightdrive-glyph"] || ""),    // its quick task's icon when the card shows the app's (#4518)
                // A rule's: the signal its text was filled from, so Claude sees it only when it may see that (#4822)
                cause: hints["x-nightdrive-cause"] === undefined ? undefined : String(hints["x-nightdrive-cause"]),
                ownLater: (n.actions || []).some(a => a.text === "Later")
            }
            s.relabel(row, n)
            row.group = Groups.key(row.app, String(hints["x-nightdrive-group"] || ""))
            const stack = hints["x-dunst-stack-tag"] || hints["x-canonical-private-synchronous"] || ""
            if (stack) row.tag = row.app + "\n" + stack
            // The earlier one this replaces (Same.twin), and what this one sets off (Same.decide)
            const twin = Same.twin(s.history.concat(s.popups.map(p => p.entry)), row)
            const does = Same.decide(old, prev, same, twin, row, s.shownAtReload)
            const others = s.history.filter(h => h.uid !== row.uid && (!twin || h.uid !== twin.uid))
            // (twin's notification closes as its row goes: onHistoryChanged)
            s.history = n.transient ? others : [row].concat(others).slice(0, s.maxHistory)
            if (twin && s.live[twin.uid] && s.live[twin.uid].transient) s.live[twin.uid].expire()
            if (does.announce) s.announce(row, n, hints)
            if (!s.dnd && !s.locked && does.chime) s.chime(row, n)
            n.tracked = true
            if (!old) {
                s.live = Object.assign({}, s.live, { [row.uid]: n })
                n.closed.connect(reason => s.closed(row.uid, reason))
            }
            // Handed over again after a reload: its popup comes back only if it was showing
            if (!does.popup) {
                if (n.transient) n.expire()
                return
            }
            s.pop({ uid: row.uid, n: n, entry: row })
        }
    }

    // A click on a popup: the app's default action if it has one, otherwise its window comes up (hypr/scripts/focus-app).
    // With an action, a background app's window comes up too: the app would raise itself, but Hyprland ignores its
    // activation (rules.lua, #5266) so that a new message doesn't show special:bg on its own
    function activate(p) {
        const def = p.n.actions.find(a => a.identifier === "default")
        if (!def) openApp(p.entry)
        if (def) {
            def.invoke()                   // closes the notification unless the app marked it resident
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/focus-app", "--background",
                                     p.entry.app, p.entry.entry, p.entry.wmclass || ""])
        }
        if (p.n && !p.n.resident) p.n.dismiss()
        remove(p.uid)
    }
    // The notification menu: a row's app comes up; × forgets a row (and its popup, if it's still shown)
    function openApp(row) {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/focus-app", row.app, row.entry, row.wmclass || ""])
    }
    // A JSON hint, or its default when it is none or not of that shape
    function hinted(v, empty) {
        try {
            const d = JSON.parse(String(v || ""))
            return Array.isArray(empty) === Array.isArray(d) && typeof d === "object" && d !== null ? d : empty
        } catch (e) { return empty }
    }
    // Later on the card (#4490): the notification becomes a quick task in Tasks (tasks quick add) and goes, popup and
    // row. Only where Tasks is installed, the row has something to open (its link, else its app's window) and the
    // notification has no Later of its own
    readonly property string tasksCmd: Quickshell.env("HOME") + "/.local/bin/tasks"
    FileView { id: tasksThere; path: s.tasksCmd; printErrors: false }     // only whether Tasks is there
    function canLater(row) {
        return tasksThere.loaded && !!row.app && !row.ownLater
            && ((row.open || []).length > 0 || !!row.entry || !!row.wmclass)
    }
    // The quick task goes to tasks as JSON on stdin (--stdin), never as options: a body or app name starting with "-"
    // read as one made tasks exit 2 (#4758). The popup goes at once; the row and the app's notification only once the
    // quick task is kept (exit 0). Otherwise the row stays and a notification says why.
    function later(row) {
        const lucide = (row.icon || "").startsWith("lucide:")
        const icon = row.icon && !lucide && !row.icon.startsWith("image:") ? row.icon : ""
        // The card's own Lucide icon, else the one its sender named (Mail): kept with the quick task (#4518)
        const glyph = lucide ? row.icon.slice(7) : row.glyph || ""
        const d = { title: row.summary || row.app, body: row.body || "", icon: glyph,
                    app: { name: row.app, entry: row.entry || "", icon: icon, wmclass: row.wmclass || "" } }
        if ((row.open || []).length) d.open = row.open
        if (row.clear && row.clear.topic) d.clear = row.clear
        remove(row.uid)
        laterJob.createObject(s, { uid: row.uid, input: JSON.stringify(d) })
    }
    Component {
        id: laterJob
        Process {
            id: job
            property int uid
            property string input
            running: true
            stdinEnabled: true
            command: [s.tasksCmd, "quick", "add", "--stdin"]
            stderr: StdioCollector { id: laterErr }
            onStarted: { write(input); stdinEnabled = false }   // the end of stdin ends the read
            onExited: code => {
                if (code === 0) s.forget(job.uid)
                else Quickshell.execDetached(["notify-send", "-a", "Tasks", "-h", "string:x-nightdrive-src:notifications",
                    "-h", "string:x-nightdrive-glyph:list-todo", "Couldn't keep it for later",
                    laterErr.text.trim().split("\n").pop() || ("tasks quick add exited with " + code)])
                job.destroy()
            }
        }
    }
    function forget(uid) {
        if (live[uid]) live[uid].dismiss()
        history = history.filter(h => h.uid !== uid)
    }
    // The popups go (the menu opened); the notifications stay open for the history. Do not disturb leaves the pinned ones.
    function dismissAll() { for (const p of popups.slice()) hide(p.uid) }
    function quiet() { for (const p of popups.slice()) if (!p.entry.pinned) hide(p.uid) }

    IpcHandler {
        target: "notifications"
        function toggleDnd(): string { s.dnd = !s.dnd; if (s.dnd) s.quiet(); return String(s.dnd) }
        function setDnd(on: bool): void { s.dnd = on; if (on) s.quiet() }
        function getDnd(): string { return String(s.dnd) }
        function dismissAll(): void { s.dismissAll() }
        function clear(): void { s.history = [] }
        function count(): int { return s.history.length }
        // The card's Later on the newest notification that has one (#4490): its title, "" for none. Tests, and the
        // keys of a script
        function later(): string {
            const row = s.history.find(h => s.canLater(h))
            if (!row) return ""
            s.later(row)
            return row.summary || row.app
        }
        // The rows as JSON (app, summary, body, time, tag, expires): tests, and `nightdrive notifications list`
        function rows(): string { return JSON.stringify(s.history.map(h => ({ app: h.app, summary: h.summary, body: h.body, time: h.time, tag: h.tag, expires: h.expires, group: h.group, pinned: h.pinned, cause: h.cause }))) }
        // Takes away what an app sent with this stack tag, popup and row; how many (`nightdrive notifications remove`:
        // the undo of Claude's notifications_send)
        function removeTag(app: string, stack: string): int {
            const gone = s.history.filter(h => h.tag === app + "\n" + stack)
            for (const h of gone) { s.remove(h.uid); s.forget(h.uid) }
            return gone.length
        }
    }
}
