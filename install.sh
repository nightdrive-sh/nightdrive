#!/bin/bash
# Sets up this environment on Fedora 44 or 45: Fedora Asahi Remix's or Aurora's Minimal image on an Apple Silicon Mac, the
# netinstall's "Fedora Custom Operating System" on a PC (x86_64) or in a virtual machine, or the KDE edition of
# either (installs from before 25.10.2026: KDE stays, as a fallback session). Nightdrive adds what it needs
# (packages.txt and the machine's packages-pc.txt or packages-asahi.txt) instead of removing a desktop's apps. Which
# machine it is comes from `nightdrive platform machine` (asahi | pc | vm): the notch setting, the keyboard question and
# --remove-unused are for asahi, a PC gets its display and keyboard settings in config/hypr/local.lua and, with an
# NVIDIA card, the driver from RPM Fusion.
#   ./install.sh               says what it will do and waits for Enter (on a Mac still on Asahi Minimal's us keyboard
#                              layout it first asks for the layout), takes sudo's password and runs unattended:
#                              updates the system, installs packages, fonts, links the configs, gives a Minimal system
#                              the desktop's settings (graphical boot, the firewall as on Fedora KDE, SSH off if nobody
#                              uses it), installs Claude Code, Tailscale and Apostrophe (ALWAYS), Nightdrive's apps
#                              (Mail, Contacts, Deck, Ferry), the login screen and boot splash (active from the next
#                              boot: the splash, then the desktop under the login screen as its lock) and the optional
#                              parts that are Default on in plugins.txt. Removes nothing, and ends with what changed and
#                              the way back (kept in ~/.local/state/nightdrive/install.txt).
#   ./install.sh --yes         doesn't wait for Enter (without a terminal it never does)
#   ./install.sh --choose      first lists the optional parts (1Password, web apps…, plugins.txt) and, on a Mac, the
#                              removals to tick or untick. Home Assistant, if chosen, asks for its address at the end.
#   ./install.sh --with 1password,slack   these parts on top of the defaults (ids: --dry-run lists them)
#   ./install.sh --without youtube       the defaults without these (--with and --without combine; with --choose they
#                                        set what starts ticked)
#   ./install.sh --all / --none / --defaults   every optional part / none / the defaults (Default on in plugins.txt);
#                              the ALWAYS parts and the apps are in with each (--without leaves one out)
#   ./install.sh --keyboard "fi mac"   the keyboard layout and variant (xkb names, e.g. "de", "us intl") for the login
#                              screen, the desktop and the text console, without asking
#   ./install.sh --dry-run     says what it would do, with the optional parts' ids and the packages' names, and stops
#   ./install.sh --remove-unused  on a Mac, also removes what one seldom uses (packages-remove-asahi.txt)
#   ./install.sh --no-greeter  no Nightdrive login screen: the distribution's own where there's one (Fedora KDE's; pick
#                              "Hyprland" there), otherwise greetd's text login, which starts the desktop after it
#   ./install.sh --no-autologin  the Nightdrive login screen before the desktop starts, instead of as its lock
#   ./install.sh --no-splash   keeps Fedora's boot splash and the GRUB menu
#   ./install.sh --vm          the virtual machine settings even if it isn't detected as one (docs/vm.md)
#   ./install.sh --no-nvidia   leaves an NVIDIA card's driver alone (e.g. one installed by hand); docs/pc.md
# --choose needs a terminal. What was skipped can be added later: launcher › System › Install (Recommended, Webapp,
# Plugins), or `nightdrive plugins install ID`.
# Run as a regular user; sudo asks for the password once at the start.
# Its parts are in install.d (sourced): say.sh what it prints, plan.sh the start, changes.sh the end, parts.sh the
# optional parts.
# shellcheck disable=SC2034,SC2154  # the variables it shares with them
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd)
again="cd $(printf %q "$repo") && ./install.sh$( (( $# )) && printf ' %q' "$@" || true)"
for f in say changes parts plan; do . "$repo/install.d/$f.sh"; done
# Part of Nightdrive like Claude Code, so not asked: Tailscale is quiet until it's logged in, Apostrophe opens the .md
# files (Welcome's do-it-yourself path shows the apps' READMEs in it). Nightdrive's own apps (group app in plugin.conf:
# Mail, Contacts, Deck, Ferry, Notes, Tasks, Calendar) are too, Mail, Contacts and Calendar quiet until their accounts
# are set up, Ferry until Tailscale is (its server listens on 127.0.0.1 only). Folders in plugins/, so their packages
# and services stay out of the core.
ALWAYS=(tailscale apostrophe)
machine=""; nvidia=1; secureboot=0; greeter=1; autologin=1; splash=1; dry=0; choose=0; yes=0   # machine: "" = detected
# Off unless asked for: a list of packages can't tell who mounts a network disk (nfs-utils, cifs-utils), logs in with a
# work account (sssd) or a smart card (opensc) or has a USB Wi-Fi adapter, and they cost little where they are unused
remove=0
base=""; with=""; without=""; keyboard=""   # base: all | none | defaults, "" = the defaults
usage() { sed -n '/^#   \.\/install\.sh /,/^# Run as a regular user/p' "$0" | sed 's/^# \{0,1\}//'; }
while (( $# )); do
  case $1 in
    --vm) machine=vm ;;
    --no-nvidia) nvidia=0 ;;
    --greeter) ;;              # the default now; still accepted
    --no-greeter) greeter=0 ;;
    --no-autologin) autologin=0 ;;
    --no-splash) splash=0 ;;
    --all) base=all ;;
    --none) base=none ;;
    --defaults) base=defaults ;;
    --choose) choose=1 ;;
    --with=*) with+=,${1#*=} ;;
    --without=*) without+=,${1#*=} ;;
    --with|--without) [[ -n ${2:-} ]] || { echo "$1 needs a list of ids, e.g. $1 deck,youtube" >&2; exit 2; }
                      if [[ $1 == --with ]]; then with+=,$2; else without+=,$2; fi; shift ;;
    --keyboard=*) keyboard=${1#*=} ;;
    --keyboard) [[ -n ${2:-} ]] || { echo "--keyboard needs a layout, e.g. --keyboard \"fi mac\"" >&2; exit 2; }
                keyboard=$2; shift ;;
    --dry-run) dry=1 ;;
    --remove-unused) remove=1 ;;
    -y|--yes) yes=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1 (see ./install.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
(( choose )) && [[ ! -t 0 ]] && { echo "--choose needs a terminal to ask in" >&2; exit 2; }

# --- What would fail halfway, or go to the wrong home, stops here, before anything is changed ---
(( EUID )) || die "Run this as your own user, not root: sudo asks for the password when it's needed."
command -v dnf >/dev/null || die "Nightdrive installs on Fedora 44 or 45 (dnf not found)."
[[ ! -e /run/ostree-booted ]] || die "This is an atomic Fedora (Silverblue, Kinoite…): its system can't be changed the way Nightdrive needs." \
  "Use a regular Fedora 44 or 45: https://nightdrive.sh"
os_name=$(. /etc/os-release; echo "$PRETTY_NAME"); wrong_version=0
[[ $(. /etc/os-release; echo "$ID $VERSION_ID") == @(fedora|fedora-asahi-remix)" "@(44|45) ]] || wrong_version=1

pkgs() { grep -vE '^\s*(#|$)' "$1" | tr '\n' ' '; }
# packages.txt's for this machine (config/system/packages): without tuned-ppd where TLP or power-profiles-daemon has its
# place (power), as dnf would refuse the whole list
core=$("$repo/config/system/packages" "$repo/packages.txt" | tr '\n' ' ')
power=$("$repo/config/system/packages" --power)
# The names of these that are installed (rpm prints "package X is not installed" for the rest)
installed() { (( $# )) && rpm -q --qf '%{NAME}\n' "$@" 2>/dev/null | grep -v ' ' | sort -u | tr '\n' ' ' || true; }

# --- The login screen in use now: "" (a text console) or its unit's name ---
dm=$(basename "$(readlink /etc/systemd/system/display-manager.service 2>/dev/null)" .service)
# Whether it is Nightdrive's already (a second run): greetd with a config of switch.sh's
ours=0; [[ $dm == greetd ]] && grep -qsE 'greeter\.sh|switch\.sh' /etc/greetd/config.toml && ours=1
# One to keep with --no-greeter: the one in use (any, also a greetd of the user's own), or one that is installed
# (Fedora KDE's is plasmalogin, an older one's sddm). Fedora Minimal has none: it gets greetd's text login then
# (config/greeter/switch.sh: OTHER_DMS, text)
# (|| true: systemctl fails when there are none, and pipefail with set -e would end the script silently)
other_dm=$(systemctl list-unit-files --no-legend plasmalogin.service sddm.service gdm.service lightdm.service 2>/dev/null | wc -l || true)
[[ -z $dm || $ours == 1 ]] || other_dm=1

# --- The machine: asahi | pc | vm, its display adapters and the keyboard layout Fedora's installer set ---
platform="$repo/config/hypr/scripts/platform"
[[ -n $machine ]] || machine=$("$platform" machine)
remix=$("$platform" remix)   # aurora | asahi | "": whose kernel, Mesa and speaker protection a Mac has; those stay
gpus=$("$platform" gpu)
read -r kb_layout kb_variant _ <<<"$("$platform" keyboard)"
# The keyboard layout: Asahi Minimal's first boot doesn't ask for it and leaves it us, and the password is typed with it
# already at the first lock, so a Mac asks here, once (not on a second run: setup.json's welcome is written at the end).
# --keyboard sets it on any machine. Set with localectl after sudo, read again by the login screen's installer.
kb_valid() {  # kb_valid LAYOUT [VARIANT]: names xkb knows
  [[ $1 =~ ^[a-z0-9_-]+$ && ${2:-} =~ ^[a-z0-9_-]*$ ]] || return 1
  localectl list-x11-keymap-layouts 2>/dev/null | grep -qx "$1" || return 1
  [[ -z ${2:-} ]] || localectl list-x11-keymap-variants "$1" 2>/dev/null | grep -qx "$2"
}
kb_set=""; kb_ask=0
if [[ -n $keyboard ]]; then
  read -r kb_a kb_b _ <<<"$keyboard"
  kb_valid "$kb_a" "${kb_b:-}" || { echo "--keyboard: not a layout (and variant) xkb knows: $keyboard (localectl list-x11-keymap-layouts)" >&2; exit 2; }
  kb_set="$kb_a${kb_b:+ $kb_b}"
elif [[ $machine == asahi && $kb_layout == us && -z ${kb_variant:-} && -t 0 ]] \
     && ! grep -qs '"welcome"' "$HOME/.local/state/nightdrive/setup.json"; then
  kb_ask=1
fi
if (( kb_ask && !dry )); then
  title "Keyboard layout"
  echo "$os_name leaves it us, and the login screen's password is typed with it. Type the layout and"
  echo "its variant, e.g. \"fi mac\", \"de mac\", \"gb mac\" (the Mac variants), or press Enter to keep us."
  while true; do
    read -rp "Keyboard layout: " kb_a kb_b _
    [[ -z $kb_a ]] && break
    if kb_valid "$kb_a" "${kb_b:-}"; then kb_set="$kb_a${kb_b:+ $kb_b}"; break; fi
    echo "  not a layout (and variant) xkb knows: localectl list-x11-keymap-layouts, list-x11-keymap-variants LAYOUT"
  done
  echo
fi
[[ -z $kb_set ]] || read -r kb_layout kb_variant _ <<<"$kb_set"
# Only plain xkb names go into the Lua strings (local.lua below)
[[ $kb_layout =~ ^[a-z0-9_,-]+$ ]] || kb_layout=us
[[ ${kb_variant:-} =~ ^[a-z0-9_,-]*$ ]] || kb_variant=""
kb_desc="keyboard: $kb_layout${kb_variant:+ $kb_variant}"
# hyprland.lua's own layout is the Finnish Mac one. A PC always gets the system's layout in local.lua, a Mac or a VM only
# when the system's isn't Finnish: otherwise a US or German Mac would type with the Finnish layout
own_kb=0; [[ $machine == pc || $kb_layout != fi ]] && own_kb=1
kb_lua="hl.config({ input = { kb_layout = \"$kb_layout\", kb_variant = \"$kb_variant\" } })   -- the system's layout (localectl), not the Finnish Mac one"
# NVIDIA: Hyprland needs the proprietary driver (nouveau is too slow and lacks features); a PC only, a VM has its own adapter
[[ $machine == pc && " $gpus " == *" nvidia "* ]] || nvidia=0
case $machine in
  asahi) machine_desc="Apple Silicon Mac ($([[ $remix == aurora ]] && echo "Aurora" || echo "Fedora Asahi Remix"), $kb_desc)" ;;
  vm)    machine_desc="virtual machine ($kb_desc)" ;;
  *)     machine_desc="PC ($(uname -m)${gpus:+, graphics: $gpus}, $kb_desc)" ;;
esac
# The machine's own packages (packages-pc.txt, packages-asahi.txt; a VM has none, nor is any of them for Aurora)
own_pkgs=$repo/packages-$machine.txt; [[ -f $own_pkgs && -n $("$repo/config/system/packages" "$own_pkgs") ]] || own_pkgs=""
# Under QEMU/KVM (Garage, GNOME Boxes, virt-manager, UTM) its guest agent, which Fedora Minimal lacks: without it the host
# can't shut the VM down (the power button it falls back to is Nightdrive's to ignore) or set its clock (#1577)
guest_agent=0
[[ $(systemd-detect-virt --vm 2>/dev/null) == @(qemu|kvm) ]] && ! rpm -q qemu-guest-agent >/dev/null 2>&1 && guest_agent=1

# --- What Fedora Minimal leaves as a server's (Fedora KDE has the desktop's): done after the packages ---
# It starts to a text console (multi-user.target), where no login screen starts
to_graphical=0; [[ $(systemctl get-default 2>/dev/null) == graphical.target ]] || to_graphical=1
# firewalld picks its settings by the edition when it's installed (its posttrans, by VARIANT_ID): a server's
# FedoraServer zone, which lets in little more than ssh, and polkit's server rule, which asks the password for every
# change. The polkit link tells which, without root
fw_desktop=0
[[ $(readlink /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy 2>/dev/null) == *.server.policy.choice ]] && fw_desktop=1
# fw: firewalld | off | other NAME | none. firewall: whether Remote login's rules will hold
fw=$("$repo/config/system/firewall" status); fw_ports=$("$repo/config/system/firewall" in-use)
firewall=0; [[ $fw == @(firewalld|none) ]] && firewall=1
# SSH: off | on (stays, with Nightdrive's rules) | "" (not on, or Remote login looks after it already: a second run).
# Off only when it is on by the preset (Minimal's 90-default; KDE's 81-desktop turns it off), not by the user, and
# nobody uses it: not over ssh itself, which would cut the install's own connection, nor with a session open (the one a
# tmux or su without SSH_CONNECTION is in) or a key to log in with
# A second run: Remote login's, or the user's own, whatever there is of a firewall (#4543: its zone, looked for below,
# isn't there without firewalld, and SSH went off)
before=0; { [[ -e /etc/nightdrive/sshd.conf ]] || grep -qs '"welcome"' "$state/setup.json"; } && before=1
ssh=""; ssh_keys=0
grep -qsE '^[[:space:]]*[^#[:space:]]' "$HOME/.ssh/authorized_keys" "$HOME/.ssh/authorized_keys2" && ssh_keys=1
if (( !before )) && { systemctl -q is-active sshd.service || systemctl -q is-enabled sshd.service; } 2>/dev/null; then
  ssh=on
  [[ -z ${SSH_CONNECTION:-} && $ssh_keys == 0 && -z $(ss -Htn state established '( sport = :22 )' 2>/dev/null) \
     && $(systemctl list-unit-files --no-legend sshd.service 2>/dev/null | awk '{ print $2, $3 }') == "enabled enabled" ]] && ssh=off
fi
# mako shows the notifications on another Wayland desktop: link.sh masks it, as only one program can
mako=0; [[ $(systemctl --user list-unit-files --no-legend mako.service 2>/dev/null | awk '{ print $2 }') == @(|masked) ]] || mako=1

# --- What a Mac seldom uses (packages-remove-asahi.txt) of what this system has: removed only with --remove-unused ---
removable=()
[[ $machine != asahi ]] || read -ra removable <<<"$(installed $("$repo/config/system/packages" "$repo/packages-remove-asahi.txt"))"

# --- The optional parts (install.d/parts.sh), and what will happen (install.d/plan.sh) ---
read_parts "$base"
toggle_listed "$with" 1
toggle_listed "$without" 0
(( !choose )) || choose_parts
chosen=(); for i in "${!ids[@]}"; do [[ ${on[i]} == 1 ]] && chosen+=("$i"); done
missing=$(missing_packages)
show_plan
if (( dry )); then show_details; exit 0; fi
echo
# --remove-unused in a terminal lets dnf ask before it removes anything (docs/install.md), so not "asks nothing" then
if (( remove && !yes )) && [[ -t 0 ]]; then
  echo "It takes 10-30 minutes; after your password it asks only before removing what a Mac seldom uses. Reboot when it's done."
else
  echo "It takes 10-30 minutes and asks nothing after your password. Reboot when it's done."
fi
# One keypress, as sudo asks nothing when it was used a moment ago (bootstrap.sh's git). Without a terminal, no question
if [[ -t 0 ]] && (( !yes )); then
  printf '%sPress Enter to start%s, or Ctrl+C to leave everything as it is. ' "$c_ok" "$c_0"
  read -r _ || exit 1
fi

# sudo once: the system update and the compiling take long, and the password asked again halfway would stop the
# install. Kept alive until the script exits.
sudo -v || die "sudo didn't work, so nothing was changed." \
  "Your user must be an administrator (in the group wheel; as root: usermod -aG wheel $USER, then log in again)," \
  "and sudo needs a terminal for the password: over ssh, ssh -t."
started=1; at="Start"
watch_errors
while sleep 50; do kill -0 $$ 2>/dev/null || exit; sudo -n -v 2>/dev/null; done &
keepalive=$!
look=()   # what failed without stopping the install, for the end

phase "System update"
if [[ -n $kb_set ]]; then
  # Before the packages: the login screen's installer and local.lua below read it
  step "Keyboard layout: $kb_set (the login screen, the desktop and the text console)"
  sudo localectl set-x11-keymap "$kb_layout" "" "${kb_variant:-}"
fi
if (( remove && ${#removable[@]} )); then
  # Before the update, which would otherwise download new versions of them only for them to go minutes later
  step "Removing what a Mac seldom uses (packages-remove-asahi.txt)"
  # dnf also removes what only they needed: the packages.txt ones already here are marked as wanted first
  keep=$(installed $core)
  [[ -z $keep ]] || sudo dnf mark user -y $keep >/dev/null
  # What needs them goes along, which only dnf's own list tells: it asks, where someone can answer
  ask=(-y); [[ -t 0 ]] && (( !yes )) && ask=()
  sudo dnf remove "${ask[@]}" "${removable[@]}" || info "Not removed: the install goes on"
  left=" $(installed "${removable[@]}")"; gone=()
  for p in "${removable[@]}"; do [[ $left == *" $p "* ]] || gone+=("$p"); done
  (( ! ${#gone[@]} )) || changed "Removed" "${gone[*]}" "sudo dnf install ${gone[*]}"
fi
# On Fedora KDE an older image would otherwise get a half-updated KDE: file conflicts
step "Updating Fedora (the longest part)"
sudo dnf upgrade --refresh -y

phase "Packages"
step "Hyprland (Nightdrive's COPR @nightdrive/nightdrive, Hyprland's own packages only)"
"$repo/setup-hyprland-repo.sh"
# Before it: Fedora's nwg-panel supplements hyprland, and dnf would install that panel along (config/system/dnf-excludes.conf)
sudo install -Dm644 "$repo/config/system/dnf-excludes.conf" /etc/dnf/libdnf5.conf.d/90-nightdrive.conf
sudo dnf install -y $(pkgs "$repo/packages-hyprland.txt")
step "Fedora's packages (packages.txt)"
sudo dnf install -y $core
# install leaves a package that KDE (or, on Asahi Minimal, initial-setup: the sound) already pulled in marked as a
# dependency, and removing that would take it along
sudo dnf mark user -y $core >/dev/null
# Printing (docs/printing.md): cups' install turns cups.socket on by Fedora's preset but doesn't start it, which would
# leave the print dialogs without printers until the next boot. --now in case the preset didn't
sudo systemctl enable --now cups.socket
if [[ -n $own_pkgs ]]; then
  step "This machine's packages (${own_pkgs##*/})"
  # --skip-unavailable: one this architecture lacks (microcode_ctl is x86 only)
  sudo dnf install -y --skip-unavailable $(pkgs "$own_pkgs")
  keep=$(installed $(pkgs "$own_pkgs" | tr ' ' '\n' | grep -v '^@'))
  [[ -z $keep ]] || sudo dnf mark user -y $keep >/dev/null
fi
if (( guest_agent )); then
  step "QEMU guest agent (the host shuts the virtual machine down and sets its clock through it)"
  sudo dnf install -y qemu-guest-agent
  # udev starts it when the host's channel (virtio-port org.qemu.guest_agent.0) is there; started now for this boot
  sudo systemctl start qemu-guest-agent.service 2>/dev/null || true
fi
# The system locale's languages (localectl: LANG and the LC_ ones, e.g. fi_FI's times with en_US's messages). The
# netinstall installs only the language picked there; Asahi's image has them all (glibc-all-langpacks)
if ! rpm -q glibc-all-langpacks >/dev/null 2>&1; then
  langpacks=$(localectl status 2>/dev/null | grep -oE '(LANG|LC_[A-Z]+)=[a-z]{2,3}_' | sed 's/.*=/glibc-langpack-/; s/_$//' | sort -u || true)
  langpacks=$(for p in $langpacks; do rpm -q "$p" >/dev/null 2>&1 || echo "$p"; done)
  [[ -z $langpacks ]] || sudo dnf install -y --skip-unavailable $langpacks
fi
# Text recognition in those languages too: their tesseract packs, and ocr-languages naming them (eng+fin), unless the
# user's file is there already (config/system/ocr-languages, #5267)
ocr=$("$repo/config/system/ocr-languages" --packages)
ocr=$(for p in $ocr; do rpm -q "$p" >/dev/null 2>&1 || echo "$p"; done)
[[ -z $ocr ]] || sudo dnf install -y --skip-unavailable $ocr
"$repo/config/system/ocr-languages" --write
# One that came with Hyprland before the exclude above (a second run of install.sh). Weak: only Hyprland's supplement
# brought it; one installed on purpose, or that another package of the user's needs, stays
if [[ $(dnf -q -C repoquery --installed --setopt=disable_excludes='*' --qf '%{reason}' nwg-panel 2>/dev/null) == "Weak Dependency" ]]; then
  step "Removing nwg-panel, a second panel dnf had brought along with Hyprland"
  sudo dnf remove -y --setopt=disable_excludes='*' nwg-panel
fi
if (( nvidia )); then
  # RPM Fusion's driver, built for each kernel by akmods. With Secure Boot the module is signed with a key of this machine's
  # own (kmodgenca), which has to be enrolled at the next boot: listed at the end.
  step "NVIDIA driver (RPM Fusion: akmod-nvidia)"
  "$repo/setup-rpmfusion.sh" free nonfree   # its keys checked by fingerprint before its release RPMs go in
  mokutil --sb-state 2>/dev/null | grep -q 'SecureBoot enabled' && secureboot=1
  if (( secureboot )); then
    sudo dnf install -y akmods mokutil openssl
    sudo kmodgenca -a
  fi
  sudo dnf install -y akmod-nvidia
  # Built now for the newest kernel (the one the reboot starts), not at the first boot with a black screen meanwhile
  kernel=$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}\n' kernel-core | sort -V | tail -1)
  sudo akmods --force --kernels "$kernel" || true
  modinfo -k "$kernel" nvidia >/dev/null 2>&1 || info "The driver didn't build for $kernel yet; akmods tries again at the next boot (sudo journalctl -u akmods)."
fi

phase "Your settings"
# The MacBook's settings (with the Finnish keyboard) are hyprland.lua's own; another machine or keyboard gets its own in
# local.lua (not in the repo)
if [[ $machine == asahi ]] && (( !own_kb )); then
  :
elif [[ -e $repo/config/hypr/local.lua ]]; then
  step "config/hypr/local.lua already exists, leaving it as is (delete it to regenerate the $machine settings, $kb_desc)"
elif [[ $machine == asahi ]]; then
  step "Keyboard (config/hypr/local.lua): $kb_layout${kb_variant:+ $kb_variant}"
  cat > "$repo/config/hypr/local.lua" <<LUA
-- Generated by: ./install.sh (Apple Silicon Mac). Machine-specific; delete this file and run ./install.sh to regenerate it.
$kb_lua
LUA
elif [[ $machine == vm ]]; then
  step "Virtual machine settings (config/hypr/local.lua)"
  { cat <<'LUA'
-- Generated by: ./install.sh (virtual machine). Machine-specific; delete this file and run ./install.sh to regenerate it.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 2.0 })   -- Parallels "Best for Retina display"; "Scaled": launcher › Settings › Display
hl.config({ cursor = { no_hardware_cursors = true } })                              -- in VMs the hardware cursor is often invisible
LUA
    (( !own_kb )) || echo "$kb_lua"
  } > "$repo/config/hypr/local.lua"
else
  step "PC settings (config/hypr/local.lua): display scale by Hyprland, keyboard $kb_layout${kb_variant:+ $kb_variant}"
  cat > "$repo/config/hypr/local.lua" <<LUA
-- Generated by: ./install.sh (PC). Machine-specific; delete this file and run ./install.sh to regenerate it.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })   -- by the display's size and resolution; launcher › Settings › Display
$kb_lua
LUA
fi

# Firefox makes its profile at its first start, and link.sh themes only a profile that exists. A headless start makes
# the same default-release profile now, so Firefox looks like Nightdrive the first time it opens. Stopped once its
# startup is through (sessionCheckpoints.json), or after 30 s. Its root is ~/.mozilla/firefox where that was there
# before Firefox 147 (which makes new ones under ~/.config/mozilla), so both are looked at (#4728).
ff_has() { local p; for p in "$HOME"/.config/mozilla/firefox/*.default-release "$HOME"/.mozilla/firefox/*.default-release; do
  [[ -e $p$1 ]] && return 0; done; return 1; }
if command -v firefox >/dev/null && ! ff_has ""; then
  step "Firefox profile"
  firefox --headless about:blank >/dev/null 2>&1 & ff=$!
  for _ in {1..60}; do ff_has /sessionCheckpoints.json && break; sleep 0.5; done
  # || true: one that ended by itself can't be killed, and wait returns the killed Firefox's status (143): set -e would
  # end the whole install on either
  kill "$ff" 2>/dev/null || true
  wait "$ff" 2>/dev/null || true
fi
step "Settings and commands (links into ~/.config and ~/.local)"
mkdir -p "$state"
# The some 200 links as a number, the rest (what was moved aside, removed or failed) as it is
"$repo/link.sh" | awk '/^linked /{ n++; next } /^ok /{ next } { print "     " $0 } END { print "     " n + 0 " new links" }'
(( !mako )) || changed "mako" "turned off, as Nightdrive shows the notifications" "systemctl --user unmask mako.service"
step "Flathub (Flatpak apps, for your user only)"
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
[[ -z $(pkgs "$repo/flatpaks.txt") ]] || flatpak install --user -y --noninteractive flathub $(pkgs "$repo/flatpaks.txt")
# Fonts, ble.sh, GTK settings, default apps: also run by `nightdrive update`
save_gtk
"$repo/setup-user.sh" | as_steps
# Part of the desktop (⌘⌥Enter, the launcher's questions, the usage limits in the top bar), so not asked. setup-claude.sh
# checks the release's signature and puts it in ~/.local/bin, where it keeps itself up to date.
step "Claude Code"
if [[ -x $HOME/.local/bin/claude ]]; then info "already installed"
else "$repo/setup-claude.sh" || look+=("Claude Code isn't installed. Run again: ${repo/#$HOME/\~}/setup-claude.sh"); fi

phase "System settings"
if [[ $machine == asahi ]]; then
  if [[ $remix == aurora ]]; then
    step "Notch: the display uses the full top edge (aurora-control notch on)"
    "$repo/config/system/aurora-notch" on || look+=("The notch wasn't turned on. Run: aurora-control notch on")
  else
    step "Notch: the display uses the full top edge (appledrm.show_notch=1, from the next boot)"
    # For the kernels to come too, not only the boot entries there are now (#5566)
    sudo "$repo/config/system/kernel-args" add appledrm.show_notch=1
  fi
  step "Trackpad: palm rejection (from the next login)"
  "$repo/config/system/libinput-quirks"
fi
# The firewall before Remote login: its zone is a copy of the default one (config/system/firewall: a computer without one
# gets firewalld, a server's settings become the desktop's, and one of the user's own is left as it is)
fw_zone() { sudo sed -n 's/^DefaultZone=//p' /etc/firewalld/firewalld.conf 2>/dev/null | tail -1 || true; }
if [[ $fw == none ]]; then
  step "Firewall: firewalld, as this computer has none"
  if "$repo/config/system/firewall" on; then
    changed "Firewall" "firewalld, turned on. Open: SSH, ports above 1024${fw_ports:+, and what you had in use: $fw_ports}" \
      "sudo systemctl disable --now firewalld"
  else
    (( $? == 3 )) || look+=("The firewall wasn't turned on. Run again: ${repo/#$HOME/\~}/config/system/firewall on")
    firewall=0
  fi
# Only on firewalld that is on: one turned off stays off and another firewall as it is, as the plan says (#4728)
elif [[ $fw == firewalld ]] && (( fw_desktop )); then
  step "Firewall: a desktop's settings, as on Fedora KDE (the FedoraWorkstation zone)"
  was=$(fw_zone)
  "$repo/config/system/firewall" desktop
  [[ $(fw_zone) == "$was" ]] || changed "Firewall" "the FedoraWorkstation zone, in place of ${was:-public}: ports above 1024 are open" \
    "sudo firewall-cmd --set-default-zone=${was:-public}"
fi
# sshd on by Fedora Minimal's preset (ssh above) and not yet looked after by Remote login (its zone): its setup below
# would take it for the user's choice and trust the networks it's on now. Off, until Settings › Remote login
if [[ $ssh == off ]] && ! sudo firewall-cmd --permanent --get-zones 2>/dev/null | tr ' ' '\n' | grep -qx nightdrive-home; then
  step "SSH off: nobody uses it here (launcher › Settings › Remote login turns it on)"
  sudo systemctl disable --now sshd.service
  changed "SSH" "turned off" "launcher › Settings › Remote login (or: sudo systemctl enable --now sshd)"
fi
# The files Nightdrive keeps in /etc, each its own (a drop-in), so nothing of the user's is replaced: the sleep hook, the
# dnf hook, the power and F6 keys, the connectivity check, inotify's limit, and sshd's rules (no root login, no passwords
# once ~/.ssh/authorized_keys has a key, #1741). The list is sync's, which nightdrive update runs too
step "Sleep, power button, network check, sshd's rules (config/system)"
# dnf's hook touches it: the desktop watches it for what dnf installed or removed
[[ -e /var/lib/nightdrive/dnf-changed ]] || sudo install -Dm644 /dev/null /var/lib/nightdrive/dnf-changed
"$repo/config/system/sync" || look+=("Some of the system files weren't put in place. Run again: nightdrive update")
# sshd already on before the install (as in a VM reached over ssh) would otherwise stay open on every network until
# Remote login is turned off and on, or the next update runs this
step "Remote login: SSH only over Tailscale and on the networks you allow"
if out=$(sudo "$repo/config/hypr/scripts/remote-login" setup); then info "$out"
elif (( $? == 1 )); then info "nothing to do"
else look+=("Remote login's firewall rules weren't set. Run again: nightdrive update"); fi
[[ $ssh != on ]] || changed "SSH" "$(ssh_rules)" "launcher › Settings › Remote login (its rules: /etc/ssh/sshd_config.d/10-nightdrive.conf)"

phase "Login screen and boot"
# Fedora Minimal starts to a text console (multi-user.target), where no login screen starts
if (( to_graphical )); then
  step "Boot to the login screen (systemctl set-default graphical.target)"
  sudo systemctl set-default graphical.target
fi
switch=${repo/#$HOME/\~}/config/greeter/switch.sh
if (( greeter )); then
  # Autologin: the desktop starts under the login screen as its lock, so the screen changes hands once at boot
  step "Nightdrive's login screen (from the next boot)"
  "$repo/config/greeter/install.sh"
  if (( autologin )); then "$repo/config/greeter/switch.sh" autologin; else "$repo/config/greeter/switch.sh" on; fi
  if [[ $dm == greetd && $ours == 0 ]]; then
    changed "Login" "Nightdrive's, in place of your own greetd settings" "sudo cp /etc/greetd/config.toml.orig /etc/greetd/config.toml"
  elif (( !ours )); then
    changed "Login" "Nightdrive's login screen${dm:+, in place of $dm}" "$switch $( (( other_dm )) && echo off || echo "text   (a plain text login)")"
  fi
elif (( ! other_dm )); then
  # --no-greeter on Fedora Minimal: no login screen to keep, so greetd's text login (greetd is in packages.txt)
  step "Text login (greetd's agreety), from the next boot"
  "$repo/config/greeter/switch.sh" text
else
  step "The login screen stays as it is (--no-greeter)"
fi
if (( splash )); then
  step "Boot splash, GRUB menu hidden (from the next boot)"
  [[ $(plymouth-set-default-theme 2>/dev/null) == nightdrive ]] || \
    changed "Boot" "Nightdrive's splash; Esc at boot shows the GRUB menu" "${repo/#$HOME/\~}/config/splash/install.sh off"
  "$repo/config/splash/install.sh"
fi

# Last of the unattended part. One that fails doesn't stop the rest: it's listed at the end, and can be run again from
# the launcher (System › Install) or with `nightdrive plugins install ID`.
# NIGHTDRIVE_INSTALL: an installer that would open its app for a first setup (Mail) leaves that to the first start.
phase "Apps"
failed=(); n=0
for i in "${chosen[@]}"; do
  n=$((n + 1)); step "${names[i]} ($n of ${#chosen[@]})"
  NIGHTDRIVE_INSTALL=install.sh "$repo/bin/nightdrive" plugins install "${ids[i]}" || failed+=("${ids[i]}")
done
(( ! ${#failed[@]} )) || look+=("Not installed: ${failed[*]}. Run again: nightdrive plugins install ID")
# The apps were offered now, the ones left out (--without, --choose) too: nightdrive update installs an app only on an
# install that has never had it (bin/nightdrive, offer_apps)
offered=$state/apps-offered
{ cat "$offered" 2>/dev/null || true; for i in "${!ids[@]}"; do if [[ ${bundled[i]} == 1 ]]; then echo "${ids[i]}"; fi; done; } \
  | sort -u > "$offered.tmp" && mv "$offered.tmp" "$offered"
"$repo/bin/nightdrive" plugins installed >/dev/null
"$repo/config/fuzzel/sync-apps"
# The first login opens Welcome to Nightdrive (config/welcome), which sets up the rest with Claude. Only an install that
# has never had it: `nightdrive update` never writes this, and a second run of install.sh leaves its state as it is.
setup_state=$state/setup.json
if ! jq -e 'has("welcome")' "$setup_state" >/dev/null 2>&1; then
  { jq '.welcome = "pending"' "$setup_state" 2>/dev/null || jq -n '{ welcome: "pending" }'; } > "$setup_state.tmp" && mv "$setup_state.tmp" "$setup_state"
fi

# The end: what changed and the way back, what failed, then what to do now, numbered (the reboot first; Welcome to
# Nightdrive asks about the rest), and the way out of a broken login screen apart from it, so it doesn't read as one
# more step
save_report
n=0
next() { n=$((n + 1)); printf '  %s%d.%s %s\n' "$c_head" "$n" "$c_0" "$1"; shift; (( $# == 0 )) || info "$@"; }
printf '\n%sNightdrive is installed.%s\n' "$c_ok" "$c_0"
show_changes
# Shown and kept in install.txt: the next run starts its own list, or one months later listed these as its changes. Only
# here, at a finished run's end: one cut off halfway keeps its list for the run that completes it.
rm -f "$CHANGES"
echo
echo "  This list is kept in ${REPORT/#$HOME/\~}."
if (( ${#look[@]} )); then
  printf '\n%sNeeds a look (the error is above)%s\n' "$c_warn" "$c_0"
  printf '  - %s\n' "${look[@]}"
fi
title "Next"
if (( nvidia )) && (( secureboot )); then
  next "Before the reboot, as Secure Boot is on: sudo mokutil --import /etc/pki/akmods/certs/public_key.der" \
    "(choose a one-time password). At the reboot the blue MOK screen asks for it: Enroll MOK › Continue › Yes." \
    "Otherwise the NVIDIA driver doesn't load (docs/pc.md)."
fi
if (( greeter )); then
  next "Reboot: sudo reboot"
  next "Log in"
elif (( other_dm )); then
  next "Reboot (sudo reboot) and pick \"Hyprland\" (not \"Hyprland (uwsm-managed)\") at the login screen."
  next "Log in"
else
  next "Reboot: sudo reboot"
  next "Log in at the text login: the desktop starts after it."
fi
next "Nightdrive helps you set up your computer with Welcome to Nightdrive."
if (( greeter )); then
  # Hyprland not starting is the likely failure (a graphics driver): config/greeter/greeter.sh puts a text login in its place
  echo
  echo "If the login screen doesn't start, a text login comes up in its place (or press Ctrl+Alt+F3): log in, and"
  if (( other_dm )) && [[ $dm != greetd ]]; then
    echo "start-hyprland starts the desktop. Until it's fixed, the login screen you had can take its place:"
    echo "  $switch off"
  else
    echo "start-hyprland starts the desktop. Until it's fixed, the text login can take its place:"
    echo "  $switch text"
  fi
fi
