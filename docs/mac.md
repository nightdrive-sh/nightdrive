# Nightdrive on a Mac

Nightdrive runs on an Apple Silicon Mac (M1 or M2 series) with **[Fedora Asahi Remix](https://asahilinux.org/fedora/) 44**,
next to macOS. It's used every day on a MacBook Pro 14″ with an M2 Max; other models may need a few values adjusted
([Make it yours](make-it-yours.md#this-machines-settings)).

1. In macOS's Terminal, run Asahi's installer and pick **Fedora Asahi Remix 44 Minimal**. It resizes macOS's partition
   and leaves macOS as it was.

```sh
curl --proto '=https' --tlsv1.2 https://fedora-asahi-remix.org/install | sh
```

2. Boot into Fedora, finish its first-boot setup (your user) and log in on the text console.
3. Install as in [Install](install.md). The installer first asks for the keyboard layout, as Asahi
   Minimal leaves it `us` and the login screen's password is typed with it (`--keyboard "fi mac"` answers in advance).

Fedora Asahi Remix with KDE Plasma works too, KDE staying as a fallback.

On a newer Mac (M3 and later, M5 included), where Asahi doesn't run, see [Aurora](#aurora-fedora-remix).

## What Nightdrive sets up on a Mac

- **The notch.** The display uses its full top edge (the `appledrm.show_notch=1` kernel argument, for new kernels too),
  and the top bar sits in the notch area. Booted without it, the screen is 3024x1890: `nightdrive update` puts the
  argument back (`config/system/kernel-args`), from the next boot; `appledrm.show_notch=0` of your own is kept.
- **The top-row keys** control volume, brightness, the keyboard backlight and dictation (hold Fn).
- **Sleep.** Asahi only has s2idle, where the Mac draws about 3 W asleep. Wi-Fi and Bluetooth are turned off while it
  sleeps and back on at wake-up (on a Mac only; `NIGHTDRIVE_RADIOS=0` in `/etc/nightdrive-sleep.conf` keeps them on). When a driver
  refuses to sleep, the Mac stays awake even with the lid closed: a notification then says which one.
- **What a Mac seldom uses** stays unless you ask: `./install.sh --remove-unused` removes the Minimal image's server
  services (network logins and shares, system logs, crash reports) and other Wi-Fi chips' firmware
  (`packages-remove-asahi.txt`).
- **macOS's partitions** (its disk, the boot picker's and the recovery's) are hidden from Files' sidebar. Nothing on the
  disk changes, and macOS's disk can still be opened by hand (with an APFS driver such as apfs-fuse).

## Aurora Fedora Remix

[Aurora](https://aurorasilicon.org) is another Linux for Apple Silicon, with newer Macs too
([what works on each](https://aurorasilicon.org/devices/)). Nightdrive's support for it is new: it has been in
use on one Mac, a MacBook Pro with an M5 Max (Aurora Fedora Remix 45), since December 2026. In [Aurora's installer](https://aurorasilicon.org/docs/download/) pick
**Fedora**, the minimal one, then [install](install.md) Nightdrive as on any Fedora.

The installer and `nightdrive update` recognise Aurora (`nightdrive platform remix` says `aurora`) and leave its
kernel, boot loader, graphics driver, battery service and speaker protection alone. What differs from Asahi:

- **The notch** is turned on with Aurora's own setting (`aurora-control`), not a kernel argument. If you have chosen it
  there yourself, on or off, your choice stays.
- **Sleep.** Where Aurora has deep sleep, it looks after the radios and the lid itself, and Nightdrive leaves them alone.
- **Touch ID** opens the lock screen beside the password ([how](desktop.md#a-finger-on-the-lock-screen)), and is asked by
  `sudo` and the system's password dialogs. Add a finger with `fprintd-enroll -f right-index-finger $USER`.
- **`--remove-unused`** keeps the firmware and the login parts Aurora needs, and `nightdrive minimal` refuses to run.
- **The pointer on an external display.** With Aurora's hardware cursor it wasn't seen there on an M5 Max, so Hyprland
  draws it itself while an external display is connected. To choose yourself, in `~/.config/hypr/local.lua`:
  `hl.config({ cursor = { no_hardware_cursors = 0 } })` (0 the hardware's, 1 Hyprland's).
- **§ and < on an ISO keyboard.** On an M5 Max the kernel gives these two keys of the built-in keyboard the wrong way
  round. Nightdrive puts them right with a udev rule on Macs whose firmware says the keyboard is an ISO one
  (`nightdrive platform mac-keys`); an ANSI keyboard and external ones are left alone.
- **Many displays on an M5 Max.** Aurora's driver gives one program a limited number of windows drawn on the GPU
  ([linux#7929](https://github.com/aurora-silicon/linux/issues/7929)), and with three displays Nightdrive's bar and menus
  may need more. If the driver refuses, they are drawn on the CPU until the Mac restarts. Apps aren't affected.

## What doesn't work yet

These are Asahi Linux's limits, not Nightdrive's (Aurora's differ); [Asahi's feature support](https://asahilinux.org/docs/platform/feature-support/overview/)
has the current state for each model.

- **Touch ID**: not supported on Asahi. Type your password.
- **External displays over USB-C / Thunderbolt**: not yet (work in progress). The HDMI port works on the models that have
  one (Mac mini, Mac Studio, MacBook Pro 14″ and 16″); its sound is a preview.
- **Thunderbolt and USB4**: the ports work as USB 3.
- **Hardware video encoding**: none, so Screen Mirroring encodes on the CPU (up to 1080p, with a short delay).
- **Deep sleep**: only s2idle (above).
- **16 KiB memory pages** break a few Electron apps; 1Password works.

## Good to know

- The display defaults are the MacBook's (scale 2), and rounded screen corners tuned for its display are off
  (`NIGHTDRIVE = { corners = true }` in `config/hypr/local.lua` turns them on).
- To go back to macOS, hold the power button at start-up and pick it in the boot picker.

### When the graphics stop

Rarely, the GPU stops and doesn't come back: the screen is dark or stands still, and keys do nothing. The kernel's log
then has `Job timed out on the DRM scheduler`, and Hyprland no longer answers.

- With the [Companion](companion.md#away-and-notifications) app's notifications on, your phone is told, once. With Do
  Not Disturb on it waits until that is off, and nothing comes when the kernel's log says nothing of it.
- Programs still run. Save what you can over ssh (`nightdrive doctor` there says whether this is it), then restart:
  `systemctl reboot`, or hold the power button. Nightdrive never restarts the Mac by itself.
