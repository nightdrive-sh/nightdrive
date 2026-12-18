.pragma library
// The device list shared by the top bar's BluetoothMenu and the launcher's BluetoothLevels: the bluetoothctl script
// that lists them, its parsing, their order and their icons. Split from both (#3527).

// How long Scan for devices looks. 20 s was too short: an Xbox controller put in pairing mode after pressing Scan showed
// up a few seconds before the scan ended, and BlueZ drops a device nobody paired as soon as the scan stops (#3527)
var SCAN_SECONDS = 60
// A device this strong (dBm) is near the computer, most likely the one in the user's hand: among the devices a refresh
// finds at once it goes first, ahead of a busy street's TVs and laptops found with it. It never moves a row already shown
var NEAR_RSSI = -65

// One line per device: mac|connected|paired|bonded|battery|named|rssi|icon|name (the name last: it may hold a "|").
// bonded is paired's value where BlueZ has no Bonded property (before 5.7x): pairing implied it there. Both are the
// device's own lines, not BREDR.Paired: that one is yes a moment before Bonded while pairing, which showed "pair again"
// battery is a percentage. A device whose driver has only steps (a Logitech mouse: hypr/scripts/battery-steps) has Low or
// Critical there, otherwise nothing, never BlueZ's percentage: an MX Vertical's is always 100 (#4649, #4650)
var LIST_SCRIPT =
    'systemctl is-active -q bluetooth 2>/dev/null || exit 0\n' +
    'steps=$("$HOME/.config/hypr/scripts/battery-steps")\n' +
    'bluetoothctl devices | sed "s/\\x1b\\[[0-9;]*m//g" | while read -r _ mac name; do\n' +
    '  info=$(bluetoothctl info "$mac")\n' +
    '  c=$(grep -c "Connected: yes" <<<"$info"); p=$(grep -c "^\\s*Paired: yes" <<<"$info"); n=$(grep -c "^\\s*Name:" <<<"$info")\n' +
    '  o=$(grep -c "^\\s*Bonded: yes" <<<"$info"); grep -q "^\\s*Bonded:" <<<"$info" || o=$p\n' +
    '  b=$(grep -oP "Battery Percentage: 0x\\w+ \\(\\K[0-9]+" <<<"$info")\n' +
    '  s=$(grep -oP "^$mac \\K.+" <<<"$steps") && case $s in Low|Critical) b=$s ;; *) b= ;; esac\n' +
    '  r=$(grep -oP "RSSI: 0x\\w+ \\(\\K-?[0-9]+" <<<"$info"); i=$(grep -oP "^\\s*Icon: \\K\\S+" <<<"$info")\n' +
    '  echo "$mac|$c|$p|$o|$b|$n|$r|$i|$name"\n' +
    'done'

// The paired devices' groups, in the menu's order: what is used with the computer (a mouse, keyboard, controller,
// tablet) first, then sound (headphones, speakers), then the rest (a phone). By iconFor, which guesses from the name
// where BlueZ gives no Icon
var INPUT_ICONS = ["mouse", "keyboard", "gamepad-2", "pen-tool"]
var AUDIO_ICONS = ["headphones", "speaker"]
function group(d) {
    const i = iconFor(d)
    return INPUT_ICONS.indexOf(i) >= 0 ? 0 : AUDIO_ICONS.indexOf(i) >= 0 ? 1 : 2
}

// The script's output → [{ mac, connected, paired, bonded, battery, named, icon, name }], in the menu's order, which
// keeps every row in its place while the menu is open, so a row picked with the keys is still the one Enter acts on
// (#5390; before, connecting moved a device to the top and a scan's find pushed the rest down):
// - the paired ones first, by group, then name: connecting or disconnecting only changes the row's state
// - then the devices not paired, in the order they were found: a new one goes last, near ones (NEAR_RSSI) first
//   among those found in the same refresh, then by name
// order: { mac: n }, the caller's, kept for as long as its list is shown (not reset by a scan): when each device not
// paired was first listed. A device gone from the list loses its place and comes back last
function parse(text, order) {
    const arr = [], fresh = [], rssi = {}
    for (const line of text.split("\n")) {
        const f = line.split("|")
        if (f.length < 9) continue
        rssi[f[0]] = f[6] !== "" ? parseInt(f[6]) : NaN
        arr.push({ mac: f[0], connected: f[1] !== "0", paired: f[2] !== "0", bonded: f[3] !== "0", battery: f[4],
                   named: f[5] !== "0", icon: f[7], name: f.slice(8).join("|") })
    }
    const listed = {}
    for (const d of arr) listed[d.mac] = true
    for (const mac in order) if (!listed[mac]) delete order[mac]
    const paired = arr.filter(d => d.paired), others = arr.filter(d => !d.paired)
    // A device just paired leaves the list below: its place there is given up, so unpairing it later puts it last
    for (const d of paired) delete order[d.mac]
    const near = d => rssi[d.mac] >= NEAR_RSSI
    const byName = (a, b) => a.name.localeCompare(b.name)
    for (const d of others) if (!(d.mac in order)) fresh.push(d)
    fresh.sort((a, b) => (near(b) - near(a)) || byName(a, b))
    let next = 0
    for (const mac in order) next = Math.max(next, order[mac] + 1)
    for (const d of fresh) order[d.mac] = next++
    paired.sort((a, b) => (group(a) - group(b)) || byName(a, b))
    others.sort((a, b) => order[a.mac] - order[b.mac])
    return paired.concat(others)
}

// What a row says of the battery: "80%", "Low", "" for a device that tells nothing
function batteryText(d) { return /^\d+$/.test(d.battery) ? d.battery + "%" : d.battery }

// Nameless devices (only an address: mostly nearby phones, Macs and AirTags with a changing random address) are hidden
// unless paired; "Show hidden devices" lists them too
function isHidden(d) { return !d.named && !d.paired && !d.connected }

// An input device (a controller, keyboard, mouse) paired without bonding: BlueZ didn't keep its key and refuses its
// connection, so it shows as connected but does nothing. Only pairing it anew in pairing mode helps (bt-pair --again, #3629)
function needsRepair(d) { return d.paired && !d.bonded && /^input-/.test(d.icon) }
// What the menu says while bt-pair --again waits for the device
function repairHint(d) { return "Put " + d.name + " in pairing mode: hold its pair button until its light flashes fast" }

// BlueZ's Icon (from the device's class or appearance) when it has one, else a guess from the name
var ICONS = {
    "input-gaming": "gamepad-2", "input-mouse": "mouse", "input-tablet": "pen-tool", "input-keyboard": "keyboard",
    "audio-headphones": "headphones", "audio-headset": "headphones", "audio-card": "speaker",
    "phone": "smartphone", "computer": "laptop", "video-display": "tv", "camera-video": "video", "camera-photo": "camera",
    "printer": "printer", "multimedia-player": "music"
}
function iconFor(d) {
    if (ICONS[d.icon]) return ICONS[d.icon]
    const name = d.name
    return /head|buds|airpods|wh-|wf-|sony/i.test(name) ? "headphones"
         : /mouse|mx |trackpad/i.test(name) ? "mouse"
         : /keyboard|keys/i.test(name) ? "keyboard"
         : /controller|gamepad|xbox|dualsense|dualshock|joy-con/i.test(name) ? "gamepad-2"
         : /phone|iphone|pixel|galaxy/i.test(name) ? "smartphone"
         : /watch/i.test(name) ? "watch"
         : /speaker|boom|jbl|soundbar/i.test(name) ? "speaker" : "bluetooth"
}
