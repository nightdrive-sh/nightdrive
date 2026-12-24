# VNC Display

Use an iPad, an iPhone or any tablet, phone or computer with a VNC app as one more display of this computer, as Sidecar does on a Mac. The device shows a display of its own in a free VNC app, over Tailscale, at home or away, and each device has its own workspace on it. The installer takes wayvnc, the VNC server, from Nightdrive's own COPR: Fedora 44's is too old.

## On the computer

Add the device in Settings › Other displays › Add a display: an iPad, iPhone, MacBook Pro 16-inch or 4K display, or Other device for the rest (an Android tablet, a laptop). Other device asks for its screen's width and height in pixels, and a scale shown as the size things look (Tab and ⇧Tab move between the fields).

Its row there turns its display on and off, and shows how to connect. Show QR code puts a code for the device's camera on your display, with the password beside it. The password shows only when you ask for it.

Or in a terminal, which prints the address, user name and password:

    vnc-display add ipad               # an iPad, beside your displays
    vnc-display add iphone             # an iPhone, a display for when you're away from the desk
    vnc-display add ipad --home        # also on the home Wi-Fi, without Tailscale on the iPad

- **A workspace of its own** on each device, 9 for the first (⌘9), shown in the top bar.
- **An iPad beside your displays:** the pointer slides over the edge onto it; a phone's is away.
- **There while connected:** when the device sleeps or leaves, its windows come back to workspace 1.
- **This computer's pointer and keyboard** work on it: a tap on the iPad moves the pointer there.
- **Sizes** for an iPad, iPhone, MacBook or 4K display, or your own.

## On the iPad or iPhone

1. Install Tailscale from the App Store and sign in with the same account as on this computer. Leave it on: it also works on mobile data, away from home.
2. Install RealVNC Viewer from the App Store (free; other VNC apps work too).
3. Scan the QR code from Settings › Other displays with the camera, or add a connection by hand with the address, such as `nightdrive:5900` (this computer's Tailscale name). Type the user name and password, and let the app remember them. The first time, the app asks whether to trust the computer: yes.

In RealVNC Viewer, Touch panel mode under the connection's settings makes your finger a touchpad, which is easier for small targets.

Another device works the same way with Tailscale and any VNC app: RealVNC Viewer on Android, Remmina or TigerVNC on Linux.

### On a Mac

- **TigerVNC Viewer** (free, no account: tigervnc.org, or `brew install --cask tigervnc-viewer`) is the one to use. It asks for the password every time.
- **Its size:** TigerVNC draws one pixel per point, not Retina's two, so `macbook-16` is 1728 × 1080 at scale 1. In full screen (F8 › Full screen) it fills the screen below the notch at the Mac's default size, softer than the Mac's own apps.
- **macOS's own Screen Sharing** (Finder › ⌘K, `vnc://nightdrive:5903`) connects over Tailscale once macOS Screen Sharing is on on the device's page in Settings › Other displays (on by itself for a MacBook Pro 16-inch). It asks only for the password, and only its first 8 characters count.
- **RealVNC Viewer** on a Mac wants an account.

## Limits

- One pointer and keyboard for all the displays: while you use the iPad, the desk's pointer is there too.
- No sound: it plays on this computer.
- Over mobile data the picture lags more than on Wi-Fi, and it uses data: fine for a chat or notes, not for video.

## Details

- **Workspace:** the first display gets workspace 9 (⌘9), the next 8, then 7 and 6: Workspace on its page in Settings › Other displays changes it, to any of 2–9 (1 stays on your main display). The top bar shows it as a tablet or phone icon.
- **Place:** an iPad's display is to the right of yours: the pointer slides over the edge onto it. A phone's is away, so the pointer never strays there. Place on its page in Settings › Other displays opens Arrange displays with it picked: drag it beside your displays, or to Away. Your displays keep their places: a device, connected or not, gives way to them.
- **Connected:** the display is there while the device is connected. When the device disconnects, or goes to sleep or off its network (within ~30 s), the display goes, its windows move to workspace 1 and its icon leaves the top bar; it comes back when the device connects again. While its row is on, this computer waits for the device, also after a login: turn it off in Settings › Other displays (or `vnc-display off ipad`) and nothing listens for it.
- **Size** on its page changes the display's size and scale (a connected device reconnects to it), and Name renames it. The name is also the user name in the VNC app, so change it there too. `companion` is taken by Companion's own screen.
- **Sizes:** `ipad` (11-inch), `ipad-13`, `ipad-mini`, `iphone`, `iphone-max` (Pro Max), `macbook-16` (MacBook Pro 16-inch), `display-4k` (3840 × 2160 at scale 2), or your own in pixels and scale, e.g. `2752x2064@2`. A second device of the same kind needs a name: `vnc-display add ipad ipad2`.

## In a terminal

| Command | What it does |
| --- | --- |
| `vnc-display add DEVICE [NAME]` | A new display for a device, with a password of its own. `--home`: also on the home Wi-Fi. `--beside` or `--away` changes where it goes. `--screen-sharing`: lets macOS's Screen Sharing in |
| `vnc-display show NAME` | The addresses, user name and password (`--json` for scripts) |
| `vnc-display qr NAME` | The connection as a QR code (an SVG file) |
| `vnc-display list` | The devices, their workspaces and whether they're on or connected (`--json` for scripts) |
| `vnc-display workspace NAME N` | Gives its display workspace N (2–9), its windows too: a device that has N takes this one's |
| `vnc-display place NAME PLACE` | Puts its display right, left, above or below yours, or away (out of the pointer's reach); `nightdrive arrange` places it exactly |
| `vnc-display size NAME DEVICE` | Changes its display's size and scale: a size as `add` takes it (`ipad-13`, `2560x1600@2`). A connected device reconnects |
| `vnc-display rename NAME NEW` | Renames it; the new name is also its user name in the VNC app |
| `vnc-display screen-sharing NAME on\|off` | Lets macOS's Screen Sharing in for it with the old VNC password, over Tailscale, or not. A connected device reconnects |
| `vnc-display off NAME` | Turns it off: nothing listens for it, and a connected device's display goes, its windows back to yours |
| `vnc-display on NAME` | Turns it back on, with the same password: its display comes when the device connects |
| `vnc-display remove NAME` | Forgets the device: its display and its password |

Claude can list the devices and whether they're connected (Settings › Claude › Access › Sound and display), never their passwords, and doesn't add or change them.

## Privacy

- Nothing listens until you add a device. Each one has its own port, from 5900 up, and listens only on this computer's Tailscale addresses (IPv4 and IPv6), taking connections only from Tailscale's own addresses: your devices, not a machine on the same café Wi-Fi. With `--home`, also on the home Wi-Fi it was added on, from that network, and only while you're on it.
- A connection that hasn't logged in within a minute is closed, and its display goes. One device may connect 10 times a minute.
- The QR code holds only the address. Every device has its own random password; `remove` makes it useless. The passwords are kept in `~/.config/nightdrive/vnc-display`, readable only by you.
- The connection is encrypted (RSA-AES). Apps that use Apple's own login (such as Screens), and macOS's Screen Sharing with the old VNC password for a device that has it on, are let in without it over Tailscale, which encrypts everything anyway, but not on the home Wi-Fi.

## Troubleshooting

- **The name doesn't connect** (MagicDNS off in Tailscale): use the IP address Settings › Other displays shows.

Homepage: https://github.com/any1/wayvnc
Needs: Tailscale on this computer and on the device, and a VNC app on the device
