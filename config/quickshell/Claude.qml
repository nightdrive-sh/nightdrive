pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import "SessionGroups.js" as Groups
import "SessionsHidden.js" as Hidden
import "SessionsKept.js" as Kept
import "SessionsTime.js" as Times

// The Claude Code sessions on this desktop, for the Claude menu and the bar's Claude icon. Which windows run Claude comes
// from topbar/scripts/claude-sessions (every few seconds); what each one is doing comes live from its window's title,
// which Claude Code sets: "✳ topic" when it waits for you, a spinner and the topic while it works.
// A session that finishes (or stops to ask) while you're in another window wants you: a dot in the bar and in the menu,
// gone once you go to its window.
// claude-sessions also reads Claude Code's own record of each session: its name, whether it asks you something
// (status "waiting") and its last reply's last line; one ending "✅ …" (the sign-off of a finished task) is done. The
// bottom bar (SessionsBar.qml) shows them all, while its sessions are on (BottomBar.qml, Settings › Bottom bar).
Singleton {
    id: c

    property var found: []             // claude-sessions: [{ address, pid, dir, started, openerPid, openerName, … }]
    property bool scanned: false       // claude-sessions has answered once: found is what runs, not a start's []
    // The runs of tasks just marked done in Tasks' window, left out at once (SessionsHidden.js, #5871)
    property var hiddenRuns: ({})
    // A window that closed before it said how its Done went must not hide a session for good
    Timer { id: hiddenTimer; interval: 30000; onTriggered: c.hiddenRuns = Hidden.expire(c.hiddenRuns) }
    property var wants: ({})           // address → true: finished while you were elsewhere
    property var lastState: ({})       // address → "working" | "waiting", to see the change
    property var changedAt: ({})       // address → epoch seconds its title's state last changed, as seen here
    // address → true: it asks you something and you have been to its window since it began to. Its chip hops (hop,
    // SessionChip.qml) only until then: you've seen the question, and a chip that kept on would be noise (#3126)
    property var askSeen: ({})
    // Leads (sessions that opened others, SessionGroups.js) stay leads once their openings close, so a project manager
    // keeps its group and its place in the bar while nothing of its runs: by window while it lives, and by name (if
    // it has one) in leadsFile, so also after the shell or the session restarts. The last maxLeads names are kept.
    property var leadAddrs: ({})       // address → true
    property var leadNames: []
    property bool leadsRead: false     // not before: a write then would drop the names in the file
    readonly property var keptLeads: ({ addrs: leadAddrs, names: leadNames })
    readonly property int maxLeads: 20
    readonly property string leadsFile: Quickshell.env("HOME") + "/.local/state/nightdrive/claude-leads"
    FileView {
        path: c.leadsFile; printErrors: false
        onLoaded: { c.leadNames = text().split("\n").map(l => l.trim()).filter(l => l); c.leadsRead = true }
        onLoadFailed: c.leadsRead = true
    }
    function rememberLeads() {
        const now = Groups.arrange(seen, null).leads
        const a = {}, names = leadNames.slice()
        for (const s of seen) if (leadAddrs[s.address]) a[s.address] = true   // closed windows drop out
        let named = false
        now.forEach(s => {
            a[s.address] = true
            if (s.name && names.indexOf(s.name) < 0) { names.push(s.name); named = true }
        })
        if (JSON.stringify(a) !== JSON.stringify(leadAddrs)) leadAddrs = a
        if (!named || !leadsRead) return
        leadNames = names.slice(-maxLeads)
        Quickshell.execDetached(["bash", "-c", 'mkdir -p "${1%/*}" && printf "%s\\n" "${@:2}" > "$1"', "_", leadsFile]
                                .concat(leadNames))
    }

    // Claude Code at the path terminal-or-claude runs. Looked at on start, when the launcher opens and, while it's missing,
    // twice a minute: installing it (Welcome) brings the bottom bar without a restart
    property bool installed: false
    function checkInstalled() { installCheck.running = true }
    Process {
        id: installCheck
        running: true
        command: ["test", "-x", Quickshell.env("HOME") + "/.local/bin/claude"]
        onExited: code => c.installed = code === 0
    }
    Timer { interval: 30000; repeat: true; running: !c.installed; onTriggered: c.checkInstalled() }

    // Whether the bar is there for you to see with its sessions (#3126): on the main screen, not under its drawer
    // (SessionsBar sets barVisible), nor under a fullscreen window there, and you at the computer: not locked, nor away (no input for
    // awayAfter, logind's idle hint, as Companion's presence.py reads it). While it is, it carries a session's news:
    // claude-notify sends no "done" or "waiting" notification (qs ipc call claude barShown). The lock and the idle time
    // are looked at every few seconds, only while the bar shows.
    property bool barVisible: false        // SessionsBar.visible
    property bool barSessions: false       // and its sessions are on (BottomBar.sessions, which reads this file: set, not read)
    property string barScreen: ""          // its screen's name
    property bool away: false
    readonly property int awayAfter: 300   // seconds without input
    readonly property bool barCovered: {
        const m = Hyprland.monitors.values.find(m => m.name === barScreen)
        return !!(m && m.activeWorkspace && m.activeWorkspace.hasFullscreen)
    }
    readonly property bool barShown: barVisible && barSessions && !barCovered && !away && !Notifs.locked
    Sh {
        id: presence
        // One process, as this runs all day (#5781). LockedHint: greeter/lock.qml tells logind, and hypr/scripts/lock
        // for hyprlock. A look for the lock's process would also take a preview of it for one (#4743)
        command: ["loginctl", "show-session", "auto", "-p", "LockedHint", "-p", "IdleHint", "-p", "IdleSinceHint"]
        onResult: text => c.away = Times.away(text, Date.now() / 1000, c.awayAfter)
    }
    Timer { interval: 5000; repeat: true; running: c.barVisible && c.barSessions; triggeredOnStart: true; onTriggered: presence.running = true }

    // Project managers (claude-sessions' pm: a name ending "… Project Manager" or "… PM") get a workspace of their own,
    // their sessions as tabs beside them: Hyprland does it (hypr/pm-space.lua), told here which windows are PMs, as only
    // the sessions' records have their names. Sent when the PMs change, and after a config reload, which starts its Lua afresh.
    readonly property string pmKey: found.filter(f => f.pm)
        .map(f => "0x" + addr(f.address) + "\t" + String(f.name).replace(/[\x00-\x1f]/g, "")).sort().join("\n")
    onPmKeyChanged: sendPms()
    function sendPms() {
        if (!pmKey) return
        const str = t => '"' + t.replace(/[\\"]/g, "\\$&") + '"'   // a Lua string
        const list = pmKey.split("\n").map(l => l.split("\t")).map(p => "{ a = " + str(p[0]) + ", n = " + str(p[1]) + " }")
        Quickshell.execDetached(["hyprctl", "eval", "if NightdrivePmSpaces then NightdrivePmSpaces({ " + list.join(", ") + " }) end"])
    }

    // Hyprland's addresses with or without 0x
    function addr(a) { return String(a).replace(/^0x/, "") }
    // A string, but var: on a Quickshell reload this singleton's old copy outlives its context for a moment, and a
    // window change then re-runs its Hyprland bindings to undefined, which a typed property logs as a warning ("Unable
    // to assign [undefined] to QString") that fails sandbox check. A var takes the undefined quietly.
    // The Tasks window in front with a run's task (or a project manager's project) open: that run is the active one,
    // as a terminal's session is when its window has the focus (#3903). Its chip shows active, Hyper ← / → go on from it
    // and its question counts as seen. A run has no window, so Tasks tells us what's open (tasksPage below).
    readonly property var activeAddr: {
        const t = Hyprland.activeToplevel
        if (!t) return ""
        const a = addr(t.address)
        if (t.title !== tasksTitle || !tasksPage.kind) return a
        const p = tasksPage
        const run = seen.find(s => p.kind === "task" ? s.task && String(s.task) === p.value
                                                     : !s.task && s.pmOf && s.pmOf === p.value)
        return run ? run.address : a
    }
    // The session focus() was just asked to show, until its window (or Tasks' page) answers: the bar shows it active
    // in the same frame as the click or key, not 100-800 ms later when Hyprland or Tasks gets there (#3968). Cleared
    // once activeAddr reaches it, or after pendingFor ms: a focus that never came, and the old chip is active again.
    property string pendingAddr: ""
    readonly property int pendingFor: 2500   // a Tasks not yet running shows its page ~800 ms after the click (#3956)
    // The chip the bar shows active, and where Hyper ← / → go on from: so a second key press goes on from the first
    readonly property string shownAddr: pendingAddr || activeAddr
    Timer { id: pendingTimer; interval: c.pendingFor; onTriggered: c.pendingAddr = "" }
    readonly property string tasksTitle: "Tasks"   // its window's title (plugins/tasks/app/shell.qml)
    // What the Tasks window has open (plugins/tasks/app/TasksIpc.qml sends it): kind "task" with its number, "project"
    // with its name, or "" for neither
    property var tasksPage: ({ kind: "", value: "" })

    // [{ address, dir, project, topic, state, started }] from the windows' titles. Kept apart from wants: the change
    // handler below writes wants, and a binding that read it would be re-evaluated from its own change (a binding loop).
    // looked is worked out at every change of a title, a turn of Claude's spinner too, and at every refresh of the windows;
    // seen changes only when what it says does, as the bar's groups, layout and signals all follow it (#5781).
    property var seen: []
    onLookedChanged: if (looked && JSON.stringify(looked) !== JSON.stringify(seen)) seen = looked
    readonly property var looked: {
        const tops = Hyprland.toplevels.values
        const out = []
        for (const f of found) {
            if (Hidden.hides(hiddenRuns, f)) continue
            // A run inside the Tasks window has no window (claude-sessions: address "", task its task's number, or
            // project: a project manager's run, #3886)
            if (!f.address && (f.task || f.project)) { out.push(taskRun(f)); continue }
            const t = tops.find(t => addr(t.address) === addr(f.address))
            if (!t) continue
            const title = t.title || ""
            // ✳ = waiting; any other symbol before the topic = Claude's spinner
            const m = title.match(/^(\S)\s+(.*)$/)
            const state = !m || m[1] === "✳" || /[A-Za-z0-9\u00C0-\u024F]/.test(m[1]) ? "waiting" : "working"
            const last = f.last || ""
            // Its workspace, for the bar's order of groups; a special one (negative id) counts after the numbered ones
            const ws = t.workspace ? (t.workspace.id > 0 ? t.workspace.id : 1000 - t.workspace.id) : 0
            // And its place there, for the order inside a workspace (SessionGroups.place): Hyprland gives no tiling
            // order, only the position, which the Timer below keeps fresh (moves and swaps send no event)
            const at = (t.lastIpcObject && t.lastIpcObject.at) || [0, 0]
            out.push({ address: addr(f.address), id: f.id || "", dir: f.dir, project: f.dir.replace(/\/+$/, "").split("/").pop() || "/",
                       topic: m && !/[A-Za-z0-9\u00C0-\u024F]/.test(m[1]) ? m[2] : title, state: state, started: f.started,
                       name: f.name || "", status: f.status || "", waitingFor: f.waitingFor || "", last: last,
                       ws: ws, x: at[0], y: at[1], since: f.since || 0, pid: f.pid || 0, openerPid: f.openerPid || 0, openerName: f.openerName || "",
                       pmName: f.pmName || "", projectIcon: f.projectIcon || "", projectColor: f.projectColor || "", account: f.account || "", accountDefault: f.accountDefault !== false,
                       asking: f.status === "waiting" && state !== "working",
                       done: state === "waiting" && f.status !== "waiting" && f.status !== "busy" && /^✅/.test(last) })
        }
        return out
    }
    // A Tasks run as the bar's session: its state from Claude Code's record alone (no title to read), after the windows
    // (ws), keyed by its session id where a window has its address. Its opener's name (runs_bar.py: the session that ran
    // tasks_run) is kept, so the bar groups it beside that session, a project manager, say (#3892); no PID, the run's
    // spec records only the name. pmName, its project's PM, groups it there when nobody opened it (#3981). Its account is the one runs_bar.py read from the run's settings (#3944)
    function taskRun(f) {
        const last = f.last || ""
        return { address: "task-" + f.id, task: f.task, pmOf: f.project || "", id: f.id, dir: f.dir, project: f.dir.replace(/\/+$/, "").split("/").pop() || "/",
                 topic: f.name || "", state: f.status === "busy" ? "working" : "waiting", started: f.started,
                 name: f.name || "", status: f.status || "", waitingFor: f.waitingFor || "", last: last,
                 ws: 2000, x: 0, y: 0, since: f.since || 0, pid: f.pid || 0, openerPid: 0, openerName: f.openerName || "",
                 pmName: f.pmName || "", projectIcon: f.projectIcon || "", projectColor: f.projectColor || "", account: f.account || "", accountDefault: f.accountDefault !== false, asking: f.status === "waiting",
                 background: f.background || "",   // busy, but waiting for its own agent or command (runs_bar.py, #6345)
                 done: f.status !== "busy" && f.status !== "waiting" && /^✅/.test(last),
                 parentTask: f.parentTask || 0, parentTitle: f.parentTitle || "" }   // the task it is inside, hidden while it runs (#4499)
    }
    // The same with wants, the ones that want you first, then the newest. since: when it started working or waiting
    // (the bar's time), as Claude Code's record says (claude-sessions). But that is read every few seconds and the title
    // is live: while the record's status doesn't match the title yet (a turn just began), the change seen here instead.
    function since(s) {
        const agrees = s.status && (s.status === "busy") === (s.state === "working")
        return agrees || !changedAt[s.address] ? s.since : changedAt[s.address]
    }
    readonly property var sessions: seen.map(s => Object.assign({ wants: !!wants[s.address] }, s,
                                                                { since: since(s), hop: s.asking && !askSeen[s.address] }))
                                        .sort((a, b) => (b.wants - a.wants) || (b.started - a.started))
    // Which account's a session is: its place in accounts (claude-accounts' order); 0, the default's, also for one on a
    // config dir no account lists, or one turned off (#5230: it has no icon of its own, so its sessions show there). The
    // bar's claude / claude2 icons and their menus go by it.
    function accountIndex(s) {
        const i = s.accountDefault ? 0 : accounts.findIndex(a => a.name === s.account)
        return i < 0 ? 0 : i
    }
    function wantingIn(i) { return sessions.filter(s => s.wants && accountIndex(s) === i).length }
    // The ones asking you something (the sessions bar's red question mark): the bar's robot carries it too, sessions bar or none
    function askingIn(i) { return sessions.filter(s => s.asking && accountIndex(s) === i).length }

    // working → waiting while another window is focused: it wants you
    onSeenChanged: {
        const st = {}, w = Object.assign({}, wants), at = {}
        let changed = false
        const now = Math.floor(Date.now() / 1000)
        for (const s of seen) {
            st[s.address] = s.state
            // Not on first sight (the shell restarted): only a change seen to happen
            const was = lastState[s.address]
            if (was && was !== s.state) at[s.address] = now
            else if (changedAt[s.address]) at[s.address] = changedAt[s.address]
            if (lastState[s.address] === "working" && s.state === "waiting" && s.address !== activeAddr && !w[s.address]) { w[s.address] = true; changed = true }
            if (s.state === "working" && w[s.address]) { delete w[s.address]; changed = true }   // you answered it elsewhere (ssh, the phone)
        }
        for (const a in w) if (!(a in st)) { delete w[a]; changed = true }   // closed
        lastState = st
        if (JSON.stringify(at) !== JSON.stringify(changedAt)) changedAt = at
        if (changed) wants = w
        noteAskSeen()
        rememberLeads()
    }
    onActiveAddrChanged: {
        if (pendingAddr && activeAddr === pendingAddr) pendingAddr = ""   // focus() got there
        if (wants[activeAddr]) { const w = Object.assign({}, wants); delete w[activeAddr]; wants = w }
        noteAskSeen()
    }
    // askSeen: kept for a session while it asks, set once its window has the focus (also when it began to ask while
    // you were there), dropped when it no longer asks, so the next question hops again
    function noteAskSeen() {
        const a = {}
        for (const s of seen) if (s.asking && (askSeen[s.address] || s.address === activeAddr)) a[s.address] = true
        if (JSON.stringify(a) !== JSON.stringify(askSeen)) askSeen = a
    }

    // A sound as a session asks you or finishes, while the bar shows (#3743)
    readonly property SessionsSound sound: SessionsSound { claude: c }
    // And to the signal bus, as session.started / waiting / done / ended (#3757)
    readonly property SessionsSignals toBus: SessionsSignals { claude: c }

    // Claude Code's Notification hook (hypr/scripts/claude-notify): it asked for you, from a window you're not in
    IpcHandler {
        target: "claude"
        function want(address: string): void {
            const a = c.addr(address)
            scan.running = true   // its status (asking) at once, not at the next look
            if (a === c.activeAddr || c.wants[a]) return
            const w = Object.assign({}, c.wants); w[a] = true; c.wants = w
        }
        // Hyper ← / → (bindings.lua): the previous / next session in the sessions bar's order
        // (two functions: an argument "-1" would read as an option of qs ipc call)
        function next(): void { c.step(1) }
        function prev(): void { c.step(-1) }
        // Hyper ↑ / ↓: the previous / next lead (a session with a bot and a border: it opened others)
        function nextLead(): void { c.stepLead(1) }
        function prevLead(): void { c.stepLead(-1) }
        // Hyper 1…9: the nth session in the same order (1 = the first chip); past the end, nothing
        function nth(n: int): void { const o = c.order(); if (n >= 1 && n <= o.length) c.focus(o[n - 1]) }
        // The same order as window addresses, one a line: Companion pins its project managers in it
        // (companion/lib/sessions.py), so it doesn't keep an order of its own
        function order(): string { return c.order().filter(s => !s.task && !s.pmOf).map(s => "0x" + s.address).join("\n") }   // windows only
        // The Tasks window's open page (TasksIpc.qml): task NUMBER, project NAME, or none -
        function tasksPage(kind: string, value: string): void {
            const p = kind === "task" || kind === "project" ? { kind: kind, value: value } : { kind: "", value: "" }
            if (p.kind !== c.tasksPage.kind || p.value !== c.tasksPage.value) c.tasksPage = p
        }
        // Tasks' window marks these tasks done ("5871,5872"): their runs leave the bar now; then its command has answered,
        // and a fresh look says which of them do (SessionsHidden.js)
        function tasksDone(numbers: string): void { c.hiddenRuns = Hidden.hide(c.hiddenRuns, numbers); hiddenTimer.restart() }
        function tasksSettled(numbers: string): void { c.hiddenRuns = Hidden.settle(c.hiddenRuns, numbers); scan.reread() }
        // "true" while the bottom bar is there for you to see, its sessions on (barShown): claude-notify stays quiet then
        function barShown(): string { return c.barShown ? "true" : "false" }
    }

    // The sessions in the sessions bar's order (SessionGroups.row: groups and all), its chips without the dots. The same
    // order whether the bar is on or not, so the keys work without it.
    function order() { return Groups.row(sessions, keptLeads).filter(it => it.kind === "chip").map(it => it.session) }

    // Focus goes n sessions on in that order, round from the end to the start; from a window that isn't a session, to
    // the first (or with n < 0 the last). The bar shows the new one as focused (SessionChip.active).
    function step(n) {
        const order = c.order()
        if (!order.length) return
        const i = order.findIndex(s => s.address === shownAddr)
        const k = i < 0 ? (n > 0 ? 0 : order.length - 1) : ((i + n) % order.length + order.length) % order.length
        focus(order[k])
    }

    // Focus goes to the next (n > 0) or previous lead after the focused session in the same order, round the end; from a
    // window that isn't a session, to the first (or last) lead. No leads: nothing; the only one, focused: it stays.
    function stepLead(n) {
        const chips = Groups.row(sessions, keptLeads).filter(it => it.kind === "chip")
        if (!chips.some(it => it.lead)) return
        const i = chips.findIndex(it => it.session.address === shownAddr)
        const len = chips.length
        for (let k = 1; k <= len; k++) {
            const j = i < 0 ? (n > 0 ? k - 1 : len - k) : ((i + n * k) % len + len) % len
            if (chips[j].lead) { if (j !== i) focus(chips[j].session); return }
        }
    }

    function focus(s) {
        // Shown active at once (pendingAddr above); already active, nothing to wait for
        pendingAddr = s.address === activeAddr ? "" : s.address
        if (pendingAddr) pendingTimer.restart()
        // A Tasks run has no window: it opens its task in Tasks, a project manager's its project (#3886)
        if (s.task || s.pmOf) {
            Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/tasks"].concat(s.task ? ["task", String(s.task)] : ["project", s.pmOf]))
            return
        }
        Quickshell.execDetached(["hyprctl", "dispatch", 'NIGHTDRIVE_RAISE("address:0x' + s.address + '")'])
    }
    // A new session in ~/Projects, in the terminal chosen in Default apps (hypr/scripts/terminal-or-claude); on the
    // account of that name, or without one the default
    function newSession(account) {
        const cmd = [Quickshell.env("HOME") + "/.config/hypr/scripts/terminal-or-claude"]
        Quickshell.execDetached(account ? cmd.concat(["--account", account]) : cmd)
    }

    // The Claude Code accounts (topbar/scripts/claude-accounts: [{ name, dir, default, signedIn, plan }], the default
    // first): the bar's claude and claude2 icons and their menus. Read now and then, and when a menu opens.
    property var accounts: []
    function refreshAccounts() { accountsProc.running = true }
    Sh {
        id: accountsProc
        command: [Quickshell.env("HOME") + "/.config/topbar/scripts/claude-accounts", "--json"]
        onResult: text => {
            let v = []
            try { v = JSON.parse(text) || [] } catch (e) { return }
            if (JSON.stringify(v) !== JSON.stringify(c.accounts)) c.accounts = v
        }
    }
    Timer { interval: 60000; repeat: true; running: true; triggeredOnStart: true; onTriggered: c.refreshAccounts() }

    Sh {
        id: scan
        // Through cached with 0: it always scans, and keeps the result for Tasks' window and Companion, which read it
        // from there rather than scanning again (#3999)
        command: [Quickshell.env("HOME") + "/.config/topbar/scripts/cached", "claude-sessions", "0",
                  Quickshell.env("HOME") + "/.config/topbar/scripts/claude-sessions"]
        // Not onResult, which comes before the exit code: a scan that Tasks didn't answer has the windows' rows alone,
        // and the runs stay as they were (SessionsKept.js, #5966)
        onExited: code => {
            if (scan.stale) return   // Sh.reread: a fresh one follows
            const v = Kept.after(c.found, scan.stdout.text, code)
            if (!v) return
            if (JSON.stringify(v) !== JSON.stringify(c.found)) c.found = v
            // After found, or the chip would be back for a moment; the runs kept don't know of a Done yet
            if (code === 0) c.hiddenRuns = Hidden.looked(c.hiddenRuns)
            c.scanned = true
        }
    }
    // A new window or a closed one: look again at once; otherwise every few seconds (a claude started in an open terminal)
    Connections {
        target: Hyprland
        function onRawEvent(e) {
            if (e.name === "openwindow" || e.name === "closewindow") look()
            else if (e.name === "configreloaded") c.sendPms()
        }
    }
    Timer { interval: 4000; repeat: true; running: true; triggeredOnStart: true; onTriggered: look() }
    // The windows' positions too (lastIpcObject.at), which only a refresh brings
    function look() { scan.running = true; Hyprland.refreshToplevels() }
}
