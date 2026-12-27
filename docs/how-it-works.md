# How it works

Quickshell draws the top bar, its menus and the Launcher, which use ordinary command-line tools such as `wpctl`, `nmcli`
and `dnf`. Hyprland's config is Lua, and one script derives every shade of the theme from one colour. The config is linked
from `~/dotfiles` into `~/.config`, so an edit shows as you save it. No credentials are stored in the repo: tokens stay
with each app or in 1Password.

## The top bar and its menus

**Quickshell** draws them. The modules are listed in `config/topbar/modules.jsonc`. Each gets its state from
`config/topbar/scripts/status <name>` (an icon name, a text and a class), and a click opens `<Name>Menu.qml` under it.

Icons are SVGs: Lucide by name, or `pack:name` from any [Iconify](https://icon-sets.iconify.design) set (fetched once).
Sizes are in `config/topbar/adjust.conf`; `nightdrive topbar adjust` saves yours over them in the git-ignored
`local.adjust.conf` beside it.

The menus use ordinary command-line tools such as `wpctl`, `nmcli`, `bluetoothctl`, `upower`, `tailscale`, `cliphist` and
`dnf`. Deck writes its playing state to a small JSON file, which the bar, the music menu and the Launcher read.

## Reloads and crashes

Quickshell reloads when one of its files is saved, quietly; only a reload that fails says so ("The top bar didn't
reload", with the error). If it crashes, it starts again by itself and says so. After three crashes in two minutes
it stays off: `nightdrive restart` starts it.

## The theme

`config/hypr/scripts/theme` derives every shade from one colour. It writes a small file for Quickshell, hyprlock and GTK
(`config/gtk-*/gtk.css` imports it), then reloads them.

## Where the packages come from

Fedora's own repositories have no Hyprland, so the installer takes it from Nightdrive's COPR,
[`@nightdrive/nightdrive`](https://copr.fedorainfracloud.org/coprs/g/nightdrive/nightdrive/) (aarch64 and x86_64; specs in
[nightdrive-packages](https://github.com/nightdrive-sh/nightdrive-packages)), and limits that repository to the packages
it needs:

- **Hyprland** and its packages
- **Quickshell**, which the top bar runs on (Fedora's own crashes on Hyprland 0.57)
- **Ghostty**, and **wayvnc** for VNC Display (Fedora's own is too old)

Its signing key is checked by fingerprint before dnf trusts it. On an existing install `nightdrive update` asks for sudo
once to set this up.

## More inotify instances

The installer and `nightdrive update` set `fs.inotify.max_user_instances` to 1024 in
`/etc/sysctl.d/60-nightdrive-inotify.conf`. Fedora's 128 runs out with the top bar, a few windows and terminals, and the
next program then fails to start with "Too many open files". A higher value of your own still wins.
