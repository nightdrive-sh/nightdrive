# Garage

Virtual machines from a ready-made Fedora image or any ISO, fast enough to forget they're virtual. Take a snapshot before you try something, and go back if it went wrong.

## Using it

| Keys | |
| --- | --- |
| Hyper G | Open Garage |
| `?` | Garage's keys |
| ↑ ↓ or `j` `k` | The VM above or below (`gg` `G` Home End: first, last); `1`–`9` the VM by its place in the sidebar; Ctrl ↑ ↓ from the snapshots too |
| Tab, → or `l` | To the VM's snapshots, where ↑ ↓ `j` `k` `gg` `G` Home End move and Tab ← `h` Esc come back (in a narrow window ← `h` show the VMs, → `l` the page) |
| `n` or ⌘N | New VM |
| `s` | Start, or shut down |
| ⇧S | Pull the plug |
| `Enter` or `o` | Show its display, or bring it to this workspace |
| Space | Pause, or resume |
| `p` | Send the clipboard to it, to paste there |
| ⇧P | Type the clipboard into it as keys: by the layout a VM from a disk image got from yours at its first boot, else on a US keyboard, as an installer has |
| `t` | Take a snapshot (VM stopped) |
| `Enter` in the snapshots | Go back to the snapshot |
| `r` `c` | Rename or duplicate the snapshot |
| `d`, Delete or ⌘⌫ | Delete the snapshot; outside the snapshots, a stopped VM (you type its name) |
| ⌘, | Memory, CPUs, disk, ISO and ssh user of a stopped VM |
| `r` or F2 | Rename a stopped VM |
| Mouse back, or two fingers to the right on the touchpad | Narrow window: back to the VMs |

- **Ready in a minute:** a ready-made Fedora image boots straight into your user, with sudo and your ssh key; or install from any ISO.
- **Snapshots:** take one before you try something (`t`), and go back to it if that went wrong.
- **The top bar** shows when a VM runs or boots, and its menu starts or shows one.
- **A shared clipboard:** copy here, paste in the VM, and back.
- **Your keys go to the VM** while the pointer is in its window; push the pointer over an edge to leave it.
- **Fits its window:** Nightdrive in a VM follows the window's size and scale, and its sound plays here.
- **`ssh NAME`** reaches a running VM.

## Details

- **New VM:** a ready-made image (Fedora 44 or 45: Minimal on a Mac, Cloud Base on a PC) needs no installer: its first boot makes your user, with sudo and your ssh key (~/.ssh/id_*.pub, else your ssh agent's first, as 1Password's; New VM says which). Or pick an ISO from Downloads (or ~/vm): one for another architecture (a PC's x86_64 on a Mac) is refused, as it wouldn't boot.
- **The top bar:** its garage icon lights up while a VM runs, and blinks while one boots or shuts down; a click lists your VMs to start or show.
- **Starting and stopping:** a VM is *Booting up* until its guest agent or sshd answers (at most two minutes), and *Shutting down* until qemu has gone. A shutdown that hasn't happened in a minute offers Force off.
- **The clipboard:** it is shared with a running VM by its window's focus: copy here, click the VM, paste there; copy there, click another window, paste here. Or send it by hand with `p`, or from the top bar's menu, and fetch the VM's with `garage clip --from`. What you copy here while the VM has the keyboard (a screenshot) stays. Text only, at most 256 KB, and never what a password manager marks as a password. Anything in the VM can then read and replace what you have copied: turn it off in the Settings (⌘,) of a VM you don't trust. It needs qemu-guest-agent in the VM and a Wayland desktop logged in there with wl-clipboard (Arch, for one).
- **Keys:** with the pointer in a VM's window, your keys go to the VM, except those that arrange windows: ⌘ arrows (focus), ⌘⇧ arrows (move), ⌘⇧T (float), ⌘⇧F (fullscreen), ⌘⌥− ⌘⌥+ (width), ⌘ 1–0 and ⌘⇧ 1–0 (workspaces), ⌘ drag and ⌘ right-drag. The VM doesn't get these.
- **Leaving the window:** push the pointer over any edge with a window or screen beyond it (not while a button is down). Ctrl-Alt-G gives the keyboard back with the pointer still in it, until it next moves.
- **Pause:** a paused VM frees its CPUs but keeps its memory. Resume sets its clock (with qemu-guest-agent in it); snapshots and settings still need it shut down.
- **Nightdrive in a VM:** it follows its window's size, as in UTM and Parallels, from its login screen on, and its scale is that of the screen the window is on (2 on a Mac's, 1.5 once you move it to an external screen at 1.5), until you pick one in its Settings › Display. That needs the guest agent in it and a Nightdrive newer than 0.6.1.
- **Sound:** a VM's sound plays through your speakers, as an app of its own in the mixer; it gets no microphone.
- **A bigger disk:** a disk grown in Settings grows the VM's root partition and filesystem at its next start, nothing to do in it: a Linux with systemd 256 or newer (Fedora 41+, Arch), its root the disk's last partition (ext4, xfs or btrfs; not LVM or encrypted). Another guest (Ubuntu 24.04, Windows) sees the new space unpartitioned: grow it there.
- **Snapshots:** a snapshot's duplicate shares its space on the disk. Beside each snapshot is the space it alone keeps.
- **Closing the window** doesn't stop a machine being made or a snapshot being copied. If one is cut short anyway (a crash, a power cut), the next start or change puts the VM's disk back as it was.
- **Where you were:** after a restart, an update or a crash Garage opens on the same machine and snapshot. Closed by you it opens on the same machine.
- **`ssh NAME`:** each running VM has a port of its own, kept in ~/.ssh/config.d/garage (Garage adds `Include config.d/garage` to ~/.ssh/config). It forwards the VM's port 22.
- **Where they live:** your VMs live in ~/.local/share/nightdrive/garage, and stay there if you remove Garage.
- **The host:** a VM reaches your computer's local services too: 10.0.2.2 in it is the host's 127.0.0.1. Keep that in mind before running something you don't trust in one.

## In a terminal

| Command | What it does |
| --- | --- |
| `garage` | Opens Garage, or brings it forward |
| `garage list` | The VMs, one line each |
| `garage start`, `stop`, `kill`, `pause`, `resume`, `display`, `hide [NAME]` | A VM by its name, or the only one there is |
| `garage ssh [NAME]` | `ssh NAME`: a shell in it, or a command after its name |
| `garage clip [NAME]` | What you pipe in, else the clipboard, onto its clipboard |
| `garage clip --from [NAME]` | Its clipboard, onto yours |
| `garage set NAME clip on`, `off` | Whether the clipboard is shared with it, both ways |
| `garage type [NAME] [--keymap K]` | What you pipe in, else the clipboard, typed into it as keys: for an installer's console, which has no clipboard and a US keyboard whatever yours is. A VM made from a disk image gets your layout at its first boot and is typed into by it. `K`: `us`, `fi` or `fi-mac`, for a VM whose layout is another |
| `garage rename-vm NAME NEWNAME` | A new name for a stopped VM, its ssh name too |
| `garage set NAME user USER`, `port N` | Its ssh user, or another port (if something else has its own) |
| `garage help` | Everything else: create, snapshot, restore, delete… |
| `garage install`, `uninstall` | Garage among your apps, or out of them (the VMs and qemu stay) |
| `garage restart`, `quit`, `log` | After a change to Garage, and its QML errors |

## Claude

Claude can list your VMs and their snapshots, take a snapshot of a stopped VM (a notification with Undo, which deletes it), and start or shut down a VM only after you allow it on Nightdrive's card (Settings › Claude › Access › Garage). It doesn't restore or delete snapshots or VMs.

Signals ([docs/signals.md](../../docs/signals.md)): `garage.vm.started`, `garage.vm.ready` (its guest answered), `garage.vm.stopped` (however it ended) and `garage.snapshot.done`, each with the VM's `name`, so a rule can act on them: `nightdrive rules add garage.vm.ready --notify '{name} is up'`.

## Troubleshooting

- **No shared clipboard in a Fedora VM:** Fedora's SELinux keeps the guest agent from the desktop, so there only Nightdrive in the VM (newer than 0.6.1) shares it; another desktop on Fedora doesn't (⇧P types your text instead).
- **The VM's scale or size doesn't follow:** Nightdrive 0.6.1 or older in the VM stays at 2, and one older than 0.6 keeps the size it started with, stretched: update it. Another desktop keeps the scale it set itself: change it there (another Hyprland desktop: its `monitor` line).
- **No sound from a VM:** if Garage was installed before VMs had sound, add it with `sudo dnf install qemu-audio-pipewire`.
- **A VM says *broken*:** its files are damaged or missing, and its page says why; the others work on. One without its `vm.conf` (what an older Garage left of a machine it didn't finish) can only be deleted.
- **`ssh NAME` doesn't reach an installer:** one whose sshd listens on another port than 22 (Archboot's 11838) needs one started on 22, e.g. a line typed in with ⇧P.

Needs: qemu with KVM and UEFI firmware (its installer puts them in)
Keys: Hyper G
