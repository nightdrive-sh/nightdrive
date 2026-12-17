import QtQuick
import Quickshell.Io

// The last seven days of the sensors that show them as bars (#5130), from Home Assistant's statistics through
// `nighthome days` (lib/days.py), read when a page with them comes, every few minutes while it stays, and as the day
// changes. What today's has grown since comes from the sensor itself (Blocks.days).
QtObject {
    id: root
    required property string cmd
    property var ids: []
    property var sensors: ({})          // id → { days: [change or null, …], last, reset }; null: Home Assistant has none
    property var dates: []              // the days' dates, "2026-12-14", today last
    property double until: 0            // when today ends, ms
    readonly property int every: 600000          // ms
    readonly property int settles: 60000         // ms after midnight: Home Assistant has the day's last hour by then
    property bool late: false           // the page changed while the last ones were read
    property bool failed: false         // the last read: tried again as Home Assistant comes back
    onIdsChanged: load()

    function load() {
        if (!ids.length) return
        // Yesterday's, also of a page not read since: shown on, today's count would go on top of its last day
        if (until && Date.now() >= until + settles) sensors = ({})
        if (reader.running) { late = true; return }
        late = false
        reader.asked = ids
        reader.command = [cmd, "days"].concat(ids)
        reader.running = true
    }
    // Home Assistant is there again (after a sleep, say): its day may have changed, or the last try failed
    function back() { if (ids.length && (failed || Date.now() >= until)) load() }

    property Timer again: Timer { interval: root.every; repeat: true; running: root.ids.length > 0; onTriggered: root.load() }
    property Timer midnight: Timer { onTriggered: root.load() }
    property Process reader: Process {
        property var asked: []
        stdout: StdioCollector { id: said }
        onExited: code => {
            let got = null
            if (code === 0) try { got = JSON.parse(said.text) } catch (e) {}
            root.failed = !got
            // Those of other pages go with their day: the dates are everyone's
            const next = got && got.until !== root.until ? {} : Object.assign({}, root.sensors)
            if (got) {
                root.dates = got.dates
                root.until = got.until
                for (const id of asked) next[id] = got.sensors[id] || null
                root.midnight.interval = Math.max(1000, got.until - Date.now() + root.settles)
                root.midnight.restart()
            } else for (const id of asked) if (next[id] === undefined) next[id] = null      // the reading stands in, till it is tried again
            root.sensors = next
            if (root.late) root.load()
        }
    }
}
