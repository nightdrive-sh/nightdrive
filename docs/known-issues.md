# Known issues

Problems found on a real machine that Nightdrive doesn't fix for everyone yet, usually because their cause is in another
project (a driver, an app) or they have been seen on one machine only. Each one is an issue labelled
[known issue](https://github.com/nightdrive-sh/nightdrive/issues?q=is%3Aissue%20label%3A%22known%20issue%22), with what
was seen, the cause, how to check for it in the journal and the workaround. If you run into one too, add a comment (or a
👍) there: a second report is the signal to fix it in Nightdrive itself. Found a new one with a workaround? Open it with
the *Known issue* form.

Each line's *Affects* says which system and Macs it is about, and what it was seen with. Most were found on Fedora Asahi
Remix 44, on a MacBook Pro with an M2 Max; "Aurora" is Aurora Fedora Remix 45 on a MacBook Pro with an M5 Max. "Not tried"
means just that: it may be there too.

- **[Wi-Fi takes about a minute to connect after opening the lid or moving to another access point (6 GHz)](https://github.com/nightdrive-sh/nightdrive/issues/2)**:
  keep that network on 5 GHz with `nmcli connection modify "<network>" 802-11-wireless.band a`. The Wi-Fi chip's own
  roaming ignores that and can still move to 6 GHz: turn it off with `options brcmfmac roamoff=1` in
  `/etc/modprobe.d/brcmfmac-roamoff.conf` (then restart). With it the driver (brcmfmac) takes each move for a failed
  connection: on a BCM4388 about half of the moves cut Wi-Fi for 45 seconds or until **Reset Wi-Fi** in the Wi-Fi menu.
  A fix to the driver works on one machine (#6063), but no released kernel has it. If yours does that, remove the file
  again, or take 6 GHz off that network in the access points instead.
  *Affects:* Macs whose Wi-Fi driver is brcmfmac (`lsmod | grep brcmfmac`), seen on Asahi; such a Mac on Aurora: not
  tried. The M5 Max has another driver (apple_centauri): it had its address 8 seconds after the one wake-up looked at, and
  6 GHz works.
- **[AirPlay audio to an Apple TV or HomePod plays nothing (OS 27)](https://github.com/nightdrive-sh/nightdrive/issues/3)**:
  an Apple bug; use Screen Mirroring (Settings › Other displays), which carries the sound too.
  *Affects:* every computer, as the refusal is the Apple TV's. Seen on Asahi, and an Apple TV still refused on Aurora on
  2026-12-29.
- **[The Space preview in Files (Nautilus) flashes a zoomed picture as it opens (Sushi 50)](https://github.com/nightdrive-sh/nightdrive/issues/4)**:
  harmless; the image viewer (Loupe) opens a picture without the flash. On Fedora 45 (Sushi 51.2) Space shows nothing at
  all, as Fedora's package lacks a dependency: `sudo dnf install gjs`. With it the preview opens without the zoomed flash.
  *Affects:* Nautilus only, not Nightdrive's own Files. The flash: Fedora 44 at scale 2; the missing `gjs`: Fedora 45.
  Both on any computer, seen in Nightdrive's sandbox.
- **[1Password's own keyboard shortcuts do nothing (Quick Access, Autofill)](https://github.com/nightdrive-sh/nightdrive/issues/5)**:
  Hyper P opens the app; its commands (`1password --quick-access`) can get keys in `~/.config/hypr/local.lua`.
  *Affects:* any computer, as the cause is in the app. Seen on Asahi with 1Password 8.12.40; Aurora and newer versions:
  not tried.
- **[WezTerm from Flathub doesn't open a window](https://github.com/nightdrive-sh/nightdrive/issues/7)**:
  install WezTerm's own nightly build instead: `sudo dnf copr enable wezfurlong/wezterm-nightly`, then
  `sudo dnf install wezterm`. Its build of 2026-12-28 opens, draws and takes keys on Hyprland (tried in the sandbox,
  Fedora 45 on Apple Silicon).
  *Affects:* seen on Asahi. Flathub still has the same build from February 2024; on Aurora and PCs it wasn't tried.
- **[EasyEffects stops when an autoload file is broken (headphone EQ)](https://github.com/nightdrive-sh/nightdrive/issues/8)**:
  remove the empty or broken file from `~/.local/share/easyeffects/autoload/output`, then choose an EQ again.
  *Affects:* any computer with EasyEffects 8.2.8, which Fedora 45 has too; seen on Asahi. EasyEffects has fixed it, but no
  release has the fix yet (8.3.3 doesn't).
- **[The Mac doesn't sleep after an external display was unplugged while it slept](https://github.com/nightdrive-sh/nightdrive/issues/9)**:
  a notification says so; restart the Mac, or plug the display back in. Unplug an external display while the Mac is awake.
  *Affects:* Macs with an HDMI port, seen on Asahi (kernel 7.1.13). On Aurora (7.4.0-aurora26) the driver no longer has the
  check that stopped the sleep, but it hasn't been tried with a display.
- **[An external display on HDMI isn't found when the Mac starts with it plugged in](https://github.com/nightdrive-sh/nightdrive/issues/10)**:
  unplug the HDMI cable and plug it back in, or plug the display in after the Mac has started.
  *Affects:* Macs with an HDMI port, seen once on Asahi (kernel 7.1.13). Aurora's driver handles the display's signal
  differently; not tried there.

When the cause is fixed and the workaround is no longer needed, the issue is closed and its line here goes.
