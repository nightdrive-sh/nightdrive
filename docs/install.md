# Install

On [a computer that fits](requirements.md): a PC, an Apple Silicon Mac or a virtual machine ([On a PC](pc.md),
[On a Mac](mac.md), [In a virtual machine](vm.md)). Once it runs, it keeps itself up to date ([Updating](updating.md)).

## The one-line install

On a fresh Fedora 44 or 45, logged in as your user on its text console, with a network connection:

```sh
nmcli device wifi connect "Network name" --ask   # on Wi-Fi; a cable needs nothing
curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash
```

It clones Nightdrive into `~/dotfiles`, says what it is about to do and waits for Enter. Then sudo asks for the password
once and the rest runs unattended: the system update takes a while. If it stops (a lost connection), it says where: run it
again. On a Mac it may first ask for the keyboard layout. At the end, **reboot**.

**Trying it on the system you already use?** Nightdrive removes none of your packages, apps or files. It does change:

- Your settings that it has its own for (`~/.config/hypr`, `kitty`…) are moved to `<name>.bak-<time>`.
- The login screen and the boot splash become Nightdrive's (`--no-greeter` and `--no-splash` keep yours).
- GTK apps get its fonts, icons and colours, in your other desktops too.
- SSH is limited or turned off, and a computer without a firewall gets one.

[What it changes, and the way back](#what-it-changes-and-the-way-back) has the whole list with the command
that undoes each. `--dry-run` shows what it would do, and `--choose` lets you pick the optional parts: they go after `--`,
as in `… | bash -s -- --dry-run` ([all the options](#installer-options), and
[installing by hand](#the-same-by-hand)).

If the login screen doesn't come up, log in on the text console (Ctrl+Alt+F3) and run `start-hyprland`
([more](#the-login-screen)).

## First login

**Welcome to Nightdrive** opens and helps you set up Tailscale, Mail, Contacts, Deck and Ferry: with Claude, a session for
each, or by yourself, a step at a time. Leave what you don't need. Launcher › System › *Set up Nightdrive* opens it again.

With Claude, you also choose how much it may use of your desktop ([Claude and your desktop](claude.md)). 1Password
and Thunderbird need [a step of your own](#what-stays-manual).

## The same by hand

The one-line install runs [`bootstrap.sh`](../bootstrap.sh): it installs git, clones Nightdrive into `~/dotfiles`, checks
out the release the site names (it stops if GitHub's `main` doesn't have it) and starts the installer. By hand:

```sh
sudo dnf install -y git   # a fresh Fedora has no git
git clone https://github.com/nightdrive-sh/nightdrive.git ~/dotfiles
cd ~/dotfiles
./install.sh
```

The repo can live anywhere; `~/dotfiles` is only a convention. `./link.sh` on its own (re)links the config files and is
safe to run again.

## What a minimal Fedora gets

What a desktop edition would have: it boots to the login screen, and the firewall is on and lets LocalSend and AirPlay in,
as on Fedora KDE.

SSH goes off until you turn on Remote login (Launcher › Settings), unless you use it: you install over ssh, someone is
logged in with it, or you have a key in `~/.ssh/authorized_keys`.

## What it changes, and the way back

Nightdrive removes none of your packages, apps or files. The installer lists what it did on your computer at its end, and
keeps the list in `~/.local/state/nightdrive/install.txt`.

| Changes | Back |
|---|---|
| Your settings and commands that Nightdrive has its own for (`~/.config/hypr`, `kitty`, Firefox's `user.js`…) are moved to `<name>.bak-<time>` | Move them back |
| The login screen, and the desktop starts at boot, locked | `config/greeter/switch.sh off` ([below](#the-login-screen)); `--no-greeter` keeps yours |
| The boot splash, and the GRUB menu is hidden | `config/splash/install.sh off`; `--no-splash` keeps them |
| GTK apps' fonts, icons and colours, in your other desktops too | `~/.local/state/nightdrive/gtk-before-install.sh` |
| SSH, if it stays on: only over Tailscale and on the networks you were on, no root login, and no passwords once you have a key | Launcher › Settings › Remote login |
| A server's firewall gets a desktop's zone, if firewalld is on (a zone you chose, or changed, stays) | `sudo firewall-cmd --set-default-zone=public` |
| A computer with no firewall gets firewalld, turned on: SSH, ports above 1024 and the ports in use stay open. Another firewall (ufw, nftables) isn't touched | `sudo systemctl disable --now firewalld` |
| mako is turned off, as Nightdrive shows the notifications | `systemctl --user unmask mako.service` |
| Claude Code: Nightdrive's notification hooks in `~/.claude/settings.json` (beside your own), and its terminal notifications off in `~/.claude.json` (`preferredNotifChannel`, unless you picked one) | Remove the `claude-notify` hooks; in Claude Code, `/config` › Notifications |

## Installer options

Give them to `./install.sh`, or after `--` in the curl line (`bash -s -- --choose`). `bash -s -- --dev` clones the dev
channel.

| Option | What it changes |
|---|---|
| `--dry-run` | Says what it would do, with the optional parts' ids and the packages' names, then stops |
| `--yes` | Starts without waiting for Enter (without a terminal, as in a script, it never waits) |
| `--choose` | Lists the optional parts first (and on a Mac the removals): a number ticks or unticks one, Enter continues |
| `--with 1password,slack` | These optional parts on top of the defaults |
| `--without youtube` | The defaults without these; combines with `--with`, and leaves out Tailscale or one of Nightdrive's apps (`mail`, `tasks`…) too |
| `--all` / `--none` / `--defaults` | Every optional part / none / the defaults (Apostrophe, YouTube); Tailscale and Nightdrive's apps come with each |
| `--keyboard "fi mac"` | The keyboard layout and variant for the login screen, the desktop and the text console, without asking (xkb names: `localectl list-x11-keymap-layouts`) |
| `--no-greeter` | No Nightdrive login screen. On Fedora KDE, keeps KDE's: pick **Hyprland** there, not *Hyprland (uwsm-managed)*. On Fedora Minimal, a text login that starts the desktop after the password |
| `--no-autologin` | The login screen starts the desktop after the password, instead of being its lock (black flashes at boot) |
| `--no-splash` | Keeps Fedora's boot splash and the GRUB menu |
| `--no-nvidia` | On a PC, leaves an NVIDIA card's driver alone instead of installing RPM Fusion's ([On a PC](pc.md#nvidia)) |
| `--remove-unused` | On a Mac, also removes the Minimal image's server services and other Wi-Fi chips' firmware (`packages-remove-asahi.txt`; on Aurora, less). dnf shows everything that goes and asks |
| `--vm` | The virtual machine settings, if the VM isn't detected as one ([In a virtual machine](vm.md)) |

## The login screen

If it can't start (Hyprland can't, say for a missing graphics driver), a text login comes up in its place: log in, and
`start-hyprland` starts the desktop or shows why it can't. Ctrl+Alt+F3 gives one too.

`config/greeter/switch.sh` picks the login screen:

| `switch.sh` | Login screen |
|---|---|
| `autologin` | Nightdrive's, the desktop behind it (the default) |
| `on` | Nightdrive's, starting the desktop after the password |
| `text` | A text login that starts the desktop after the password (`!bash` at its prompt for a text console), until the graphics are fixed |
| `off` | The one in use before Nightdrive's (KDE's, GNOME's gdm…); on Fedora Minimal, which has none, the text login |

### An encrypted disk

At boot the disk's password is asked as the login screen asks yours, with `DISK PASSWORD?`. If the prompt doesn't show,
Esc brings a plain text one, and an older kernel in the GRUB menu (Esc or Shift at boot) has the splash it had. After a
new display or another scale, `config/splash/install.sh` draws it anew.

On Aurora three wrong passwords stop the boot at a text screen: hold the power button and start again. A disk that the
Secure Enclave opens asks without a limit, and says when it needs the recovery key or a passphrase instead.

With `autologin` the login screen asks for yours. When they are the same, the second one is left out: the desktop opens
straight away with the startup sound, the keyring and Touch ID. After a disk password of its own the login screen asks
`USER PASSWORD?`. A disk opened without a password (a TPM) leaves the login screen as it is. Locking, sleep and logging
out always ask for the password.

## What stays manual

- **1Password**: in its Settings › Developer, turn on *SSH agent* and *Integrate with 1Password CLI*. The Launcher's
  Passwords level needs the CLI.
- **Thunderbird**, if you chose it: open it once, then run `./link.sh` again to give it Nightdrive's theme. Its profile
  doesn't exist before the first start.
- **Dictation**, if you want it: [Dictation](dictation.md).

## From Fedora KDE to Minimal

An install on Fedora KDE goes on as it is, with KDE as a fallback session. `nightdrive minimal` makes it what a fresh
install on Minimal is. Run it with `--dry-run` first: it lists what would go (KDE and what only it needed, some 600
packages) and what stays as yours, and changes nothing. Then, from Nightdrive's desktop or a text console (not Plasma):

```sh
nightdrive minimal   # asks once; --keep kate,okular keeps KDE apps you still use
```

It switches to Nightdrive's login screen, takes a read-only btrfs snapshot of the root and lets dnf remove what nothing
you keep needs. On [Aurora](mac.md#aurora-fedora-remix) it refuses.

- **What always stays**: the kernel, the boot loader and what the system needs to start or repair itself, in a virtual
  machine also its guest agents. If dnf would remove one of them, it stops first.
- **What stays too**: common command-line tools (rsync, wget, man pages…), a VPN plugin one of your connections uses, and
  cron when it has jobs.
- **KDE's settings** move to `~/.local/share/nightdrive/kde-config-<time>`.
- **Wi-Fi networks** whose password was in KDE's wallet ask for it again.

### The way back to KDE

It is printed at the end and kept in `~/.local/state/nightdrive/minimal-undo.txt`: `sudo dnf history rollback` while the
repos still have KDE's versions, or the snapshot in the root's place.

Either way, put KDE's settings back before you log in to Plasma (the file's `cp -a` line), as Plasma makes its own anew.
`/home` isn't in the snapshot, so they wait there. Once you're happy with Minimal, delete the snapshot (the same file says
how), as it holds on to KDE's files.
