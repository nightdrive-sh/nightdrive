#!/bin/bash
# Boot splash: the Nightdrive Plymouth theme, the GRUB menu hidden, and the splash kept until the login screen draws.
#   install.sh [on]   install and turn on (rebuilds the initramfs, needs sudo)
#   install.sh theme DIR [WIDTH HEIGHT SCALE]   only draw the theme into DIR, for this screen or the one given
#   install.sh version   what it would be drawn from now, which `nightdrive update` compares with the installed one's
#   install.sh off    back to Fedora's defaults (bgrt theme, GRUB menu shown, greetd waits for Plymouth to quit)
# The GRUB menu still comes up with Esc or Shift held at boot (or F8), e.g. to pick an older kernel.
# The splash asks an encrypted disk's password too. Should it ever fail to, Esc shows a plain text prompt, and the other
# kernels in the GRUB menu keep the initramfs they had: only the one that boots next is rebuilt.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
THEME=nightdrive
DROPIN=/etc/systemd/system/greetd.service.d/nightdrive-splash.conf
WAIT_DROPIN=/etc/systemd/system/plymouth-quit-wait.service.d/nightdrive-splash.conf
CONF=/etc/plymouth/plymouthd.conf

# What the installed theme was drawn from: the git trees, and whether Plymouth can be asked for Caps Lock from a script.
# Fedora's build ends plymouthd, and with it the password prompt, when its keyboard is gone or not there yet; Aurora's
# has that fixed and says so. And whether Aurora's LUKS token is here, with which the disk's password goes to the Secure
# Enclave: systemd asks for it as a PIN. `nightdrive update` installs the splash again when any of it changes.
capslock() { if rpm -q --whatprovides 'plymouth(script-keyboard-lifetime)' >/dev/null 2>&1; then echo 1; else echo 0; fi; }
enclave() { if compgen -G '/usr/lib*/cryptsetup/libcryptsetup-token-aurora-sep.so' >/dev/null; then echo 1; else echo 0; fi; }
version() { git -C "$here" rev-parse HEAD:./ HEAD:../greeter/background.jpg 2>/dev/null || true; echo "capslock $(capslock) enclave $(enclave)"; }

theme() {   # DIR [WIDTH HEIGHT SCALE]
  local dir=$1 screen; shift
  screen=${*:-$("$here/screen.sh")}
  # shellcheck disable=SC2086  # three words
  "$here/images.sh" "$dir" $screen
  { echo "SCALE = ${screen##* };"; echo "CAPSLOCK = $(capslock);"; echo "ENCLAVE = $(enclave);"; cat "$here/$THEME.script"; } >"$dir/$THEME.script"
  cp "$here/$THEME.plymouth" "$dir/"
}

# The kernel that boots next, which after an update isn't the one running; -R of plymouth-set-default-theme rebuilds the
# running one's, and the new theme wasn't seen until the update after
next_kernel() {
  local k; k=$(sudo grubby --default-kernel 2>/dev/null) || k=""
  k=${k##*/vmlinuz-}
  if [[ -n $k && -d /lib/modules/$k ]]; then echo "$k"; else uname -r; fi
}
rebuild() { sudo dracut -f --kver "$1"; }

case ${1:-on} in
  version) version ;;
  theme) shift; theme "${@:?usage: install.sh theme DIR [WIDTH HEIGHT SCALE]}" ;;
  on)
    # two-step and spinner: what `off` goes back to
    pkgs=(plymouth plymouth-plugin-script plymouth-plugin-label plymouth-plugin-two-step plymouth-theme-spinner ImageMagick jq
          jetbrains-mono-fonts)
    sudo dnf install -y "${pkgs[@]}"
    # On Fedora KDE the two-step plugin and the spinner theme are already there as KDE's dependencies, and install leaves
    # them so: marked as wanted, so removing KDE doesn't take them along
    sudo dnf mark user -y "${pkgs[@]}" >/dev/null
    tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
    theme "$tmp" >/dev/null     # whole before anything on the system changes: a failure here leaves the old one
    sudo rm -rf /usr/share/plymouth/themes/$THEME   # no files left from an earlier version
    sudo install -d -m 0755 /usr/share/plymouth/themes/$THEME
    sudo install -m 0644 "$tmp"/* /usr/share/plymouth/themes/$THEME/
    # Device pixels: the pictures are drawn at the screen's scale already and would be scaled up (blurred) otherwise
    if grep -q '^DeviceScale=' "$CONF" 2>/dev/null; then
      sudo sed -i 's/^DeviceScale=.*/DeviceScale=1/' "$CONF"
    elif grep -q '^\[Daemon\]' "$CONF" 2>/dev/null; then
      sudo sed -i '/^\[Daemon\]/a DeviceScale=1' "$CONF"
    else
      printf '[Daemon]\nDeviceScale=1\n' | sudo tee -a "$CONF" >/dev/null
    fi
    echo "Rebuilding the initramfs for the splash. Please wait, this takes a while (a minute or two)..."
    sudo plymouth-set-default-theme $THEME
    kernel=$(next_kernel)
    rebuild "$kernel"
    # Without its plugin or script Plymouth falls back to a text prompt: the disk still opens, but say so now
    if ! sudo lsinitrd --kver "$kernel" 2>/dev/null | awk '/plymouth\/script\.so$/ { a = 1 } /nightdrive\.script$/ { b = 1 } END { exit !(a && b) }'; then
      echo "The initramfs of $kernel lacks the splash: the next boot asks for the disk's password in plain text." >&2
    fi
    # The kernel's own messages stay off the screen (Fedora's defaults, kept in case they were removed)
    # vt.global_cursor_default=0: no blinking cursor on the text console between the splash and the login screen
    # kernel-args: on the kernels installed later too, not only the boot entries there are now (#5566)
    sudo "$here/../system/kernel-args" add rhgb quiet vt.global_cursor_default=0
    # Fedora's auto-hide: the menu is skipped after a boot that worked (grub-boot-success.timer marks it)
    sudo grub2-editenv - set menu_auto_hide=1
    if [[ -d /etc/greetd ]]; then
      sudo install -D -m 0644 "$here/greetd-plymouth.conf" "$DROPIN"
      sudo install -D -m 0644 "$here/plymouth-quit-wait.conf" "$WAIT_DROPIN"
      sudo systemctl daemon-reload
    fi
    # Last: without it the next `nightdrive update` tries again, had anything above failed (dracut with a full /boot)
    version | sudo install -m 0644 /dev/stdin /usr/share/plymouth/themes/$THEME/version
    echo "Done. Reboot to see it (if the disk's password isn't asked: Esc for a text prompt; if the boot hangs: Esc for the GRUB menu, or ctrl+alt+F3 and $0 off)."
    ;;
  off)
    sudo rm -f "$DROPIN" "$WAIT_DROPIN"; sudo systemctl daemon-reload
    sudo grub2-editenv - unset menu_auto_hide
    sudo "$here/../system/kernel-args" remove vt.global_cursor_default=0
    # Aurora's own theme where it is installed (its desktop images); it draws in device pixels too
    back=bgrt; [[ -d /usr/share/plymouth/themes/aurora ]] && back=aurora
    [[ $back == aurora ]] || sudo sed -i '/^DeviceScale=1$/d' "$CONF" 2>/dev/null || true
    sudo plymouth-set-default-theme "$back"
    rebuild "$(next_kernel)"
    echo "Done: the boot splash from before ($back) and the GRUB menu are back."
    ;;
  *) echo "usage: $0 [on|off|theme DIR [WIDTH HEIGHT SCALE]]" >&2; exit 2 ;;
esac
