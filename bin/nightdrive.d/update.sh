# shellcheck shell=bash
# Part of the nightdrive command (sourced by bin/nightdrive): `nightdrive update` and its helpers (offer_apps, as_root).
# The update's steps in order in one place; the repos it pulls and their counts are in repos.sh, the plugins in plugins.sh.

# update: pull Nightdrive (and a private overlay and Deck's source, if any), relink, install new packages, dnf upgrade,
# Flatpak apps, reload the desktop (launcher › Update runs this). Never pulls over local changes: a repo with uncommitted
# work or its own commits is skipped with a note. Whatever was skipped or failed is listed at the end with what to run
# by hand, and the exit status is then 1: "up to date" only when every step ran.
update() {
  local missed=() can_sudo=1 update_lockfd
  update_lock || return 1
  # sudo asks for the password only on a terminal. Without one (an agent, ssh with a command) it would fail or wait, so
  # the steps that need it are skipped and listed, unless sudo works without asking (a cached password, NOPASSWD).
  [[ -t 0 ]] || sudo -n true 2>/dev/null || can_sudo=0
  deck=${ND_UPDATE_DECK:-0}
  # Where the update started: kept over the restart below, for What's new at the end
  local was=${ND_UPDATE_WAS:-}; [[ -n $was ]] || was=$(git -C "$repo" rev-parse HEAD)
  # Hyprland reloads on every save, and a pull replaces hyprland.lua by deleting and writing it: a reload in between
  # showed "config has errors" (cannot open hyprland.lua) until the end. Off for the update; the reload below turns it
  # back on (a failed update leaves it off until the next reload or login).
  [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] && hyprctl eval 'hl.config({ misc = { disable_autoreload = true } })' >/dev/null 2>&1
  pull_repos

  # This function was read before the pull: when the pull changed this command, the rest of the update goes on in the
  # new version, or its new steps would run only next time while the files they belong with are new already (the
  # Hyprland repo step and packages-hyprland.txt, 19.10.2026). Once only; whether Deck's source came in goes along.
  # Its parts in bin/nightdrive.d were read before the pull too, so a change there counts as well.
  if [[ -z ${ND_UPDATE_AGAIN:-} ]] && ! git -C "$repo" diff --quiet "$was" HEAD -- bin/nightdrive bin/nightdrive.d; then
    echo "==> nightdrive itself was updated: going on with the new version"
    ND_UPDATE_AGAIN=1 ND_UPDATE_DECK=$deck ND_UPDATE_WAS=$was ND_UPDATE_LOCK_FD=$update_lockfd exec "$repo/bin/nightdrive" update
  fi

  # The scripts and QML pulled are live at once, and bring windows up with a function of Hyprland's config, which is
  # read again only at the end: loaded now, or no key or click reached a window for the whole update (#6158)
  [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] &&
    hyprctl eval 'dofile(os.getenv("HOME") .. "/.config/hypr/window-raise.lua")' >/dev/null 2>&1

  # The installed plugins' packages (New packages, below), gathered before the first sudo: it runs each plugin's installed
  # test, an external one's code among them, which mustn't find root cached (plugins also drops it first, #4726)
  local plugin_pk; plugin_pk=$(plugin_packages)

  # Relinked even when nothing new came in: after a `git pull` by hand the new links (this command among them) would
  # otherwise never appear. Nightdrive's link.sh first, then the overlay's, as on install.
  while read -r r; do
    [[ -x $r/link.sh ]] || continue
    echo "==> Links ($(basename "$r"))"; "$r/link.sh" | grep -v '^ok '
    (( PIPESTATUS[0] == 0 )) || missed+=("Links ($(basename "$r")): $r/link.sh")
  done < <(echo "$repo"; repos | sort -u | grep -vxF "$repo" | grep -vF "$external/")   # not an external plugin's own script

  # The settings' files from before into the shared settings folder (~/.config/nightdrive/settings, #3358, #3360): the
  # theme, the top bar, app keys, the launcher's apps and its settings, notifications and sounds, the screensaver, the clock,
  # the startup apps, Home's favorites, your themes and Claude's instructions; the plugins turned off become this
  # machine's own value, and the region is read from locale.conf, which stays. Repeatable: what is
  # already there wins, and the old file goes. The scripts and the bar move an area's files themselves when they find
  # them, so a pull by hand loses nothing either (ndsettings_legacy.py)
  echo "==> Settings"
  local moved; moved=$(python3 -I "$scripts/ndsettings.py" migrate) || missed+=("Settings: nightdrive settings migrate")
  if [[ -n $moved ]]; then sed 's/^/    /' <<<"$moved"; else echo "    up to date"; fi

  # A line the backup's default excludes gained goes once into a list written before it (#6191). Quiet when there is none
  local left_out; left_out=$(python3 -I "$repo/config/backup/lib/new_excludes.py") || missed+=("Backup's excludes: python3 $repo/config/backup/lib/new_excludes.py")
  if [[ -n $left_out ]]; then echo "==> Backup"; sed 's/^/    /' <<<"$left_out"; fi

  # The installed apps' icons: each app's install copied its icon once, so a changed one is copied again (#5170)
  echo "==> App icons"
  local icons; icons=$("$scripts/app-icons") || missed+=("App icons: $scripts/app-icons")
  if [[ -n $icons ]]; then echo "    ${icons//$'\n'/ }"; else echo "    up to date"; fi

  # Fonts, ble.sh, GTK settings, default apps (the same steps as install.sh): what was added since this install
  echo "==> Fonts, ble.sh, GTK, default apps"
  "$repo/setup-user.sh" >/dev/null || { echo "    failed: run $repo/setup-user.sh to see why"; missed+=("Fonts, ble.sh, GTK: $repo/setup-user.sh"); }

  # Claude Code, as install.sh puts it in: an install from before that (19.10.2026) gets it here. Not when it's there
  # some other way (npm, a package); once in, its own installer keeps it up to date.
  if [[ ! -x $HOME/.local/bin/claude ]] && ! command -v claude >/dev/null; then
    echo "==> Claude Code"
    "$repo/setup-claude.sh" \
      && echo "    run claude once and log in (⌘⌥Enter and the top bar's usage menu use that sign-in)" \
      || missed+=("Claude Code: $repo/setup-claude.sh")
  fi

  # The Hyprland stack's COPR (setup-hyprland-repo.sh): set up again only when it isn't as the repo wants, e.g. still
  # arcaneon/arcos (until 19.10.2026). Before New packages and the System update, which then take the packages from it.
  if ! "$repo/setup-hyprland-repo.sh" --check; then
    echo "==> Hyprland repo"
    as_root "Hyprland repo" "$repo/setup-hyprland-repo.sh"
  fi

  echo "==> New packages"
  # With the machine's own list (packages-pc.txt, packages-asahi.txt), its groups (@hardware-support) left to install.sh.
  # --skip-unavailable: one this architecture lacks (microcode_ctl is x86 only)
  # Without what this machine can't have (config/system/packages: tuned-ppd beside TLP)
  want=$("$repo/config/system/packages" "$repo/packages.txt" "$repo/packages-hyprland.txt" \
    "$repo/packages-$("$scripts/platform" machine).txt" 2>/dev/null | grep -v '^@')
  # Ferry's too (its install.sh --packages), when its step below runs: its installer comes from Ferry's repo and gets no
  # sudo cached, so a package it lacked asked for the password again at the end of a long update, unexplained (openssl
  # on Fedora Minimal, #5254).
  # Only Ferry's: an external plugin's packages= is never installed with root.
  local ferry_pk=""; ferry_here && ferry_pk=$("$repo/plugins/ferry/install.sh" --packages 2>/dev/null)
  # Text recognition's packs for the locale's languages, as install.sh adds them; none once ocr-languages exists (#5267)
  local ocr_pk; ocr_pk=$("$repo/config/system/ocr-languages" --packages 2>/dev/null || true)
  missing=$(for p in $want $ferry_pk $ocr_pk; do rpm -q --whatprovides -- "$p" >/dev/null 2>&1 || echo "$p"; done | awk '!seen[$0]++')
  if [[ -n $missing ]]; then echo "    $(echo $missing)"; as_root "New packages" sudo dnf install -y --skip-unavailable -- $missing; else echo "    none"; fi
  # …and ocr-languages naming those installed (eng+fin), so ⌘⌃S reads them
  "$repo/config/system/ocr-languages" --write | sed 's/^/    /' || true
  # install.sh marks the list's packages as wanted, so removing KDE doesn't take them along. One added to it since may
  # be here as KDE's dependency (pipewire-utils, 25.10.2026): marked too. -C: the installed ones only, no metadata download
  # The installed plugins' packages likewise (plugin.conf's packages=, marked by plugins install since 25.10.2026)
  deps=$(dnf -q -C repoquery --installed --qf '%{name} %{reason}\n' -- $want $plugin_pk 2>/dev/null | awk '/Dependency$/ { print $1 }' | sort -u)
  [[ -z $deps ]] || as_root "New packages" sudo dnf mark user -y -- $deps >/dev/null
  # Under QEMU/KVM its guest agent, as install.sh adds it: a VM installed before that (0.6.1) had none, so Garage's Stop
  # and the clock's sync didn't reach it (#4727)
  if [[ $(systemd-detect-virt --vm 2>/dev/null) == @(qemu|kvm) ]] && ! rpm -q qemu-guest-agent >/dev/null 2>&1; then
    echo "    qemu-guest-agent (the host shuts this VM down and sets its clock through it)"
    as_root "QEMU guest agent" sudo dnf install -y qemu-guest-agent && { sudo systemctl start qemu-guest-agent.service 2>/dev/null || true; }
  fi
  # nwg-panel came with Hyprland (Fedora's package supplements it) until config/system/dnf-excludes.conf, put in place
  # under System files below. One installed on purpose stays.
  if [[ $(dnf -q -C repoquery --installed --setopt=disable_excludes='*' --qf '%{reason}' nwg-panel 2>/dev/null) == *Dependency ]]; then
    echo "    removing nwg-panel (came with Hyprland; the top bar is Nightdrive's own)"
    as_root "New packages" sudo dnf remove -y --setopt=disable_excludes='*' nwg-panel
  fi
  # Printing (cups, above): installing it turns cups.socket on by Fedora's preset but doesn't start it, so no app saw a
  # printer before the next boot. Started when on and not listening; one turned off on purpose stays off
  if [[ $(systemctl is-enabled cups.socket 2>/dev/null) == enabled ]] && ! systemctl -q is-active cups.socket; then
    echo "    starting cups.socket (printing)"
    as_root "Printing" sudo systemctl start cups.socket
  fi

  # doubletake (Screen Mirroring, plugins/mirroring): built again when the tested commit in its install.sh changes.
  # Not installed when missing: it was left out at install time (or not added in Install › Plugins).
  if [[ -x $HOME/.local/bin/doubletake ]]; then
    echo "==> doubletake (Screen Mirroring)"
    dt_want=$(sed -nE 's/^ref=\$\{DOUBLETAKE_REF:-([0-9a-f]+)\}.*/\1/p' "$repo/plugins/mirroring/install.sh")
    dt_have=$(git -C "$HOME/.local/src/doubletake" rev-parse HEAD 2>/dev/null || true)
    if [[ -z $dt_want || $dt_have != "$dt_want"* ]]; then as_root "doubletake" "$repo/plugins/mirroring/install.sh"; else echo "    up to date"; fi
  fi

  # The system files install.sh puts in place (config/system/sync: its list, and what reloads each): copied again when
  # the repo's version differs or is missing
  echo "==> System files"
  # Checked first without sudo: when nothing differs, an update without a terminal has no step to list as skipped
  if "$repo/config/system/sync" --check >/dev/null; then echo "    up to date"; else as_root "System files" "$repo/config/system/sync"; fi
  # The file the dnf hook touches; Quickshell watches it only if it exists when it starts (restarted below)
  [[ -e /var/lib/nightdrive/dnf-changed ]] || as_root "System files" sudo install -Dm644 /dev/null /var/lib/nightdrive/dnf-changed

  # Remote login: SSH only over Tailscale and on the networks trusted, once (config/hypr/scripts/remote-login, 23.10.2026).
  # In the session firewalld lets a wheel user do it (on Fedora KDE without a password); over ssh only root may read its
  # config, so setup exits 2 and runs again with sudo. Its 1 is "nothing to do" either way, not a failure for as_root,
  # and the first try's "Not authorized" is left out, the sudo one following
  echo "==> Remote login"
  setup_remote_login() {   # $@: what runs it (sudo, or nothing)
    "$@" "$scripts/remote-login" setup | sed 's/^/    /'
    case ${PIPESTATUS[0]} in 0) ;; 1) echo "    up to date" ;; *) return 2 ;; esac
  }
  setup_remote_login 2>/dev/null || as_root "Remote login" setup_remote_login sudo

  # The login screen's and the boot splash's copies in /etc/greetd and /usr/share/plymouth: installed again when the repo's
  # differ (their version file: the git tree they came from). An install from before both were the default (18.10.2026)
  # is asked once whether to turn them on.
  echo "==> Login screen and boot splash"
  local asked=$HOME/.local/state/nightdrive/boot-asked did=0 a
  if systemctl -q is-enabled greetd.service 2>/dev/null; then
    # Not asked with the text login (switch.sh text), chosen in place of the login screen
    if ! grep -q -e '^\[initial_session\]' -e '^# Text login (switch.sh text)' /etc/greetd/config.toml 2>/dev/null &&
       [[ ! -e $asked && -t 0 ]]; then
      echo "    New: the boot splash goes straight over to the login screen, with the desktop starting behind it as its lock"
      echo "    (no black flashes at boot). Turning it on rebuilds the initramfs, which takes a minute or two."
      read -rp "    Turn it on? [Y/n] " a
      mkdir -p "${asked%/*}"; echo "${a:-y}" > "$asked"
      if [[ ! $a =~ ^[Nn] ]]; then
        "$repo/config/splash/install.sh" | grep -v '^Done'
        (( PIPESTATUS[0] == 0 )) || missed+=("Boot splash: $repo/config/splash/install.sh")
        as_root "Login screen" "$repo/config/greeter/switch.sh" autologin >/dev/null
        did=1
      fi
    fi
    if [[ $(cat /etc/greetd/greeter/version 2>/dev/null) != "$(git -C "$repo/config/greeter" rev-parse HEAD:./ HEAD:../hypr/vm-display.lua HEAD:../hypr/scripts/vm-display HEAD:../hypr/aurora-cursor.lua 2>/dev/null)" ]]; then
      echo "    login screen"; as_root "Login screen" "$repo/config/greeter/install.sh" >/dev/null && did=1
    fi
  fi
  if [[ $(plymouth-set-default-theme 2>/dev/null) == nightdrive ]] &&
     [[ $(cat /usr/share/plymouth/themes/nightdrive/version 2>/dev/null) != "$(git -C "$repo/config/splash" rev-parse HEAD:./ HEAD:../greeter/background.jpg 2>/dev/null)" ]]; then
    echo "    boot splash (rebuilds the initramfs, a minute or two)"; as_root "Boot splash" "$repo/config/splash/install.sh" >/dev/null && did=1
  fi
  (( did )) && echo "    takes effect from the next boot" || echo "    up to date"

  echo "==> System update"
  as_root "System update" sudo dnf upgrade --refresh -y
  update_dictation python
  # sshd's link to its rules, which only root sees, so not among System files above: looked at here, where sudo has just
  # been asked for, and only while it needn't ask again (#6147)
  if sudo -n true 2>/dev/null && ! "$repo/config/system/sync" --linked; then as_root "System files" "$repo/config/system/sync"; fi
  # The kernel arguments Nightdrive sets (the notch, the splash's): a kernel installed with a line that had lost them
  # booted without the notch (#5566). Checked without sudo; fixed on every boot entry and for the kernels to come.
  # Exit 2, only this boot lacks one: added again too, as the entry that boots next may lack it and only root sees
  # the entries, but quietly and only with sudo at hand (not a missed step while a restart is all it waits for).
  local kargs kst=0
  kargs=$("$repo/config/system/kernel-args" wanted 2>/dev/null) || kargs=""
  [[ -z $kargs ]] || "$repo/config/system/kernel-args" check >/dev/null 2>&1 || kst=$?
  if (( kst == 1 )); then
    echo "    kernel arguments: $(echo $kargs), from the next boot"
    as_root "Kernel arguments" sudo "$repo/config/system/kernel-args" add $kargs || true
  elif (( kst == 2 && can_sudo )); then
    sudo "$repo/config/system/kernel-args" add $kargs || true
  fi
  # The notch on Aurora, which has a switch of its own instead of the argument (#6126)
  if [[ $("$scripts/platform" remix) == aurora ]] && ! "$repo/config/system/aurora-notch" check; then
    echo "    notch: the display uses the full top edge"
    as_root "Notch" "$repo/config/system/aurora-notch" on || true
  fi
  # reboot.required on the signal bus (#3774), and a word here when a core package (the kernel, glibc…) came
  if [[ $("$repo/config/hypr/scripts/reboot-required" --emit 2>/dev/null) == on ]]; then
    echo "    restart the computer to use the new kernel, system libraries or kernel arguments"
  fi

  echo "==> Flatpak apps"
  flatpaks=$(grep -vE '^\s*(#|$)' "$repo/flatpaks.txt" 2>/dev/null)   # the core ones; optional apps are plugins
  # Added by install.sh; an install from before Flatpak support (13.10.2026) doesn't have it yet
  flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  [[ -n $flatpaks ]] && { flatpak install --user -y --noninteractive flathub $flatpaks \
    || missed+=("Flatpak apps: flatpak install --user flathub $(echo $flatpaks)"); }   # already installed ones are skipped
  flatpak update --user -y --noninteractive || missed+=("Flatpak apps: flatpak update --user")

  offer_apps     # before the Deck rebuild: a Deck installed there was just built

  # A Deck built from the pinned source (no package to be had, install.sh's DECK_REF): built again when the pin moves.
  # Its clone is detached there, so the pull above doesn't. Not a packaged Deck (its link) nor a source of one's own.
  local deck_src=$HOME/.local/src/deck deck_ref
  deck_ref=$(sed -n 's/^DECK_REF=\([0-9a-f]\{40\}\).*/\1/p' "$repo/plugins/deck/install.sh")
  if [[ -z ${DECK_SRC:-} && -d $deck_src/.git && ! -L $deck_src && -f $HOME/.local/bin/deck && ! -L $HOME/.local/bin/deck \
        && -n $deck_ref && $(git -C "$deck_src" rev-parse HEAD 2>/dev/null) != "$deck_ref" ]]; then
    deck=1
  fi

  # Only while Deck is installed: its source stays when the app is removed, and a rebuild would bring it back
  # No DECK_SRC of its own: install.sh builds a DECK_SRC as one's own source, which would turn a packaged Deck into a build
  (( deck )) && [[ -x $HOME/.local/bin/deck ]] && { echo "==> Deck (rebuild)"; "$repo/plugins/deck/install.sh" \
    || missed+=("Deck (rebuild): $repo/plugins/deck/install.sh"); }

  # Chat's soju (plugins/chat): built from a pinned commit (soju publishes only source), so a pin raised for a security
  # fix reaches this computer only by building it again, which install.sh --update does when the build's stamp no longer
  # matches, restarting a soju that runs (#5167). Before Ferry, whose step drops sudo: a package Go lacks may need it.
  if [[ -x $HOME/.cache/nightdrive/chat/bin/soju && $(cat "$HOME/.cache/nightdrive/chat/bin/.soju-commit" 2>/dev/null) \
        != "$(sed -n 's/^SOJU_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' "$repo/plugins/chat/backend/build-poc.sh")" ]]; then
    echo "==> Chat (soju rebuild)"
    "$repo/plugins/chat/install.sh" --update \
      || { echo "    failed" >&2; missed+=("Chat's soju: $repo/plugins/chat/install.sh --update"); }
  fi
  # Chat's top bar watcher (#5280), enabled once on a Chat installed before it (install.sh --watch: nothing elsewhere)
  "$repo/plugins/chat/install.sh" --watch || missed+=("Chat's top bar watcher: $repo/plugins/chat/bin/chat enable-watch")
  # With Chat on the Hub, the soju facing the network is the Hub's: hub.json says what it was built from, and one behind
  # the pin is built here and put there over ssh (BatchMode: a password to answer fails, listed with its command, #5188)
  local hub_chat=$repo/plugins/chat/hub/hubupdate.py hub_chat_cmd
  if [[ -d ${CHAT_HUB_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/nightdrive/chat-hub} ]] && ! python3 -I "$hub_chat" pending; then
    echo "==> Chat (the Hub's soju)"
    hub_chat_cmd=$(python3 -I "$hub_chat" run) \
      || { echo "    failed" >&2; missed+=("Chat's soju on the Hub: ${hub_chat_cmd:-nightdrive hub setup USER@HOST chat update}"); }
  fi

  # The reminders' service on the Hub's machine (hub setup … rules on, #5733), when its code is older than this
  # checkout's: a few files over ssh, no sudo. Its
  # Home Assistant part needs sudo, so run only lists that one's command (#5735).
  local hub_rules=$repo/config/hub/rules/rules_setup.py hub_rules_cmd
  if [[ -f $HOME/.local/share/nightdrive/remind-hub/service.json ]] && ! python3 -I "$hub_rules" pending; then
    echo "==> Reminders and rules (the Hub's service)"
    hub_rules_cmd=$(python3 -I "$hub_rules" run) \
      || { echo "    failed" >&2; missed+=("Reminders and rules on the Hub: ${hub_rules_cmd:-nightdrive hub setup USER@HOST rules update}"); }
  fi

  # Studio's engine (a Rust build in ~/.local/bin): built again when its source changed, or the window pulled above
  # would talk to an old one (#5184). Only while installed; no sudo, its packages came with its installer. Also where the
  # preview was installed as Soundlane (until 0.7, #5274), or left songs or settings under that name: they move over,
  # and its install becomes Studio's (soundlane_move.py).
  if [[ -x $HOME/.local/bin/nightstudio-engine ]] || python3 -I "$repo/plugins/studio/soundlane_move.py" pending; then
    echo "==> Studio engine"
    "$repo/plugins/studio/bin/nightstudio" update || missed+=("Studio engine: nightstudio install")
  fi

  # Lan Mouse (plugins/lan-mouse): upstream's build pinned in its release.conf, replaced when the pin moves (the other
  # computer must move with it). Only while installed; --update asks for no sudo.
  if [[ -x $HOME/.local/lib/nightdrive/lan-mouse/lan-mouse ]] && ! "$repo/plugins/lan-mouse/install.sh" --current; then
    echo "==> Lan Mouse"
    "$repo/plugins/lan-mouse/install.sh" --update || missed+=("Lan Mouse: $repo/plugins/lan-mouse/install.sh --update")
  fi

  # Ferry (plugins/ferry): its own app from its own repo, which the plugin installs, and Nightdrive's update brings the
  # release pinned there along. A Ferry from before (the plugin's own server, until 10.2026; its state is still in
  # Nightdrive's folder) is replaced by it here, with its phones and box: its old command and unit are gone from the plugin.
  ! ferry_here || update_ferry
  update_dictation     # last with Ferry: it drops sudo too

  # Files' Open and Save window (files picker): in place where it isn't turned off, with the portal's backends as the
  # packages above left them. The portal isn't started again, as that cuts screen sharing: it counts from the next login
  if [[ -x $HOME/.local/bin/files ]]; then
    "$HOME/.local/bin/files" picker apply || missed+=("Files' Open and Save window: files picker status")
  fi

  plugins_installed >/dev/null     # the optional parts' list, before the reload reads it (hypr/bindings.lua)
  "$repo/config/fuzzel/sync-apps" >/dev/null 2>&1 || true   # the launcher's app list, as at the end of install.sh
  if [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]]; then
    echo "==> Reloading the desktop"
    hyprctl reload >/dev/null
    "$repo/config/hypr/scripts/theme" apply >/dev/null 2>&1 {update_lockfd}>&-
    # Restarted: Quickshell doesn't watch a file that was missing when it started (e.g. the top bar's files before
    # this update linked them), and new QML types need a fresh start. Through its supervisor (an older session's
    # plain qs gets one), which stops it on any display: over SSH a plain `qs kill` missed the bar and left two
    "$repo/config/hypr/scripts/desktop-shell" restart {update_lockfd}>&-   # its qs outlives the update (update_lock)
    # hypridle reads its config only at start: restarted through hypr/scripts/idle, which writes it from the current
    # template. Its supervisor starts a new one; a session from before it gets one, which stops the old hypridle only
    # once it runs: it is the only lock handler (#4743)
    "$repo/config/hypr/scripts/idle" restart || missed+=("hypridle's new config: $repo/config/hypr/scripts/idle restart")
    # Starts with the session (hypr/autostart.lua): a session from before it gets it now; one that runs is left alone
    hyprctl eval 'NightdriveDaemon("clipboard-keep", "start")' >/dev/null
  fi
  # The old top bar (before Quickshell drew it, 13.10.2026), also when updating over SSH. Quickshell reloads its own files.
  pkill -x waybar || true

  # Nothing waits now, except system files a skipped sudo step left behind: they stay counted (update check)
  mkdir -p "$cache"; "$repo/config/system/sync" --check | wc -l > "$cache/updates"; echo 0 > "$cache/updates-notified"
  # The notes of the releases this update brought in (CHANGELOG.md): last, where they're seen when the update ends
  if ! git -C "$repo" diff --quiet "$was" HEAD -- CHANGELOG.md 2>/dev/null; then
    # A picture in the notes (![…](docs/releases/…)) is for the website and GitHub: not shown in a terminal
    echo; echo "==> What's new"; whats_new "$was" | sed -E '/^!\[[^]]*\]\([^)]*\)$/d' | cat -s | sed 's/^/    /'
  fi
  # On the signal bus when changes came in (system.json): `complete` is false when steps were skipped or failed
  if [[ $(git -C "$repo" rev-parse HEAD) != "$was" ]]; then
    local ver; ver=$(git -C "$repo" describe --tags --abbrev=0 --match 'v[0-9]*.[0-9]*.[0-9]*' 2>/dev/null)
    bus_signal update.installed update "commits:=$(git -C "$repo" rev-list --count "$was..HEAD" 2>/dev/null || echo 0)" \
      "version=${ver#v}" "channel=$(channel_name)" "complete:=$( (( ${#missed[@]} )) && echo false || echo true)"
  fi
  echo
  if (( ${#missed[@]} )); then
    echo "Nightdrive is updated, but these steps were skipped or failed:"
    printf '  - %s\n' "${missed[@]}"
    (( can_sudo )) || echo "Run nightdrive update in a terminal (sudo asks for the password there), or the commands above."
    return 1
  fi
  echo "Nightdrive is up to date."
  # An install from before #4543 on Fedora Minimal has no firewall. A new one gets it with the installer's word; here
  # nobody asked, so it is only told, once; again while a `firewall on` was cut short (its firewall-pending, #4727)
  local told=$HOME/.local/state/nightdrive/firewall-told
  if [[ ( ! -e $told || -e ${XDG_STATE_HOME:-$HOME/.local/state}/nightdrive/firewall-pending ) &&
        $("$repo/config/system/firewall" status) == none ]]; then
    echo
    echo "This computer has no firewall: with Remote login on, SSH is open on every network. To turn one on (firewalld,"
    echo "with LocalSend, AirPlay and the ports in use open):"
    echo "  ${repo/#$HOME/\~}/config/system/firewall on && sudo ${repo/#$HOME/\~}/config/hypr/scripts/remote-login setup"
    mkdir -p "${told%/*}" && : > "$told"
  fi
}

# Nightdrive's own apps (group app in plugin.conf: Mail, Deck, Contacts, Ferry) come with every install. An install that has
# never had one (from before it was an app, or before it existed) gets it here, once: each is then marked in $offered
# (install.sh marks the ones it offered, left out or not), and one marked is never installed again, so an app the user
# removed stays away. One installed already (or off) is only marked. An install from before the list (23.10.2026) has no
# record of an app removed earlier: what the app leaves behind tells (Mail's settings after `nightmail disable`, Deck's
# source, Contacts' accounts after `contacts disable`, Ferry's box), and it is marked without installing. Without sudo (can_sudo, update) it waits, unmarked, for a run in a terminal. A
# failed install is marked too, so a build that fails doesn't run again on every update: missed has the command.
# Only the repo's plugins: an external one can't install itself by naming the group. Known by its folder, not by a field
# (a description with a tab once shifted them, #4726), and found in plugin_rows: plugins would run every plugin's
# installed test, external ones' too, with sudo cached by the steps before. An app with bundled=no in its plugin.conf
# (Garage) isn't offered at all: it waits in Install › Recommended for the user to pick it.
offer_apps() {
  local a id name test dir trace apps inst did=0
  mkdir -p "${offered%/*}"; touch "$offered"
  mapfile -t apps < <(plugin_rows | awk -F'\x1f' -v r="$repo/plugins/" '$8 == "app" && $9 == r $1 { print $1 "\x1f" $2 "\x1f" $7 "\x1f" $9 }')
  echo "==> Nightdrive apps"
  for a in "${apps[@]}"; do
    IFS=$'\x1f' read -r id name test dir <<<"$a"
    grep -qxF "$id" "$offered" && continue
    [[ $(conf_value "$dir/plugin.conf" bundled) == no ]] && continue
    inst=0; (cd "$dir" && bash -c "$test" >/dev/null 2>&1) && inst=1
    case $id in
      mail) trace=$HOME/.config/nightmail ;;
      deck) trace=${DECK_SRC:-$HOME/.local/src/deck} ;;
      contacts) trace=${XDG_CONFIG_HOME:-$HOME/.config}/contacts ;;   # its accounts, kept by contacts disable
      ferry) trace=${XDG_DATA_HOME:-$HOME/.local/share}/ferry ;;      # its box and phones, kept when Ferry is removed
      *) trace="" ;;
    esac
    if (( inst )) || [[ -n $trace && -e $trace ]]; then echo "$id" >> "$offered"; continue; fi
    if (( ! can_sudo )); then
      echo "    $name is new: skipped, its installer needs sudo and there's no terminal to ask for the password" >&2
      missed+=("$name (new): run nightdrive update in a terminal"); did=1; continue
    fi
    echo "    $name is new here: installing it once (removed later, an update won't bring it back)"; did=1
    NIGHTDRIVE_INSTALL=1 plugin_install "$id" || missed+=("$name: nightdrive plugins install $id")
    echo "$id" >> "$offered"
    [[ $id == deck ]] && deck=0
  done
  (( did )) || echo "    up to date"
}

# Ferry is here for update to update: Ferry's own (its unit enabled), or the plugin's old server, whose state it moves
ferry_here() { systemctl --user -q is-enabled ferry.service 2>/dev/null || [[ -d $HOME/.local/share/nightdrive/ferry ]]; }

# update's Ferry step, run in update's shell (its can_sudo and missed)
update_ferry() {
  echo "==> Ferry"
  # Tailscale's operator setting, which Ferry's installer asks sudo for when it's missing: here, with sudo still cached,
  # so the password isn't asked again below (#5254). Only while tailscaled answers; a Tailscale that isn't running
  # yet gets it from Welcome's Ferry setup, and Ferry's installer only says so.
  # Only when Ferry is due an update: its installer touches the operator only then, and an update without a terminal
  # would otherwise list a skipped step every time.
  local prefs
  if ! "$repo/plugins/ferry/install.sh" --current 2>/dev/null \
      && command -v tailscale >/dev/null && prefs=$(tailscale debug prefs 2>/dev/null) \
      && ! grep -qF "\"OperatorUser\": \"$USER\"" <<<"$prefs"; then
    echo "    letting $USER publish Ferry on the tailnet (tailscale set --operator)"
    as_root "Ferry" sudo tailscale set --operator="$USER" || true
  fi
  # Not through as_root: Ferry's installer comes from another repo, so the sudo timestamp the steps above cached is
  # dropped first, and it gets root only by asking for the password itself (a package it lacks). What it runs is the
  # release pinned in plugins/ferry/release.conf, checked by its signature and sha256. Nothing after this step needs sudo
  # (update_dictation drops it too).
  # Its packages came with New packages and its operator setting above, so it rarely asks; when it does,
  # install.sh says why first.
  sudo -k
  "$repo/plugins/ferry/install.sh" --update \
    || { echo "    failed" >&2; missed+=("Ferry: $repo/plugins/ferry/install.sh --update"); }
}

# as_root WHAT CMD…: an update step that needs sudo (CMD is sudo itself, or a script that runs it). Skipped without a
# way to ask for the password (can_sudo, update); skipped or failed, it goes to update's list with the command.
as_root() {
  local what=$1; shift
  if (( ! can_sudo )); then
    echo "    skipped: needs sudo, and there's no terminal to ask for the password" >&2
    missed+=("$what: $*"); return 1
  fi
  "$@" && return
  echo "    failed: $*" >&2; missed+=("$what: $*"); return 1
}

# Accurate Dictation's venv, made again when a Fedora upgrade's new Python left it without its packages, or their versions
# changed (plugins/accurate-dictation/venv.sh, #6187): dictation would go on with Parakeet alone, unnoticed. In two
# parts: the Python it may need while sudo has just been asked for (update_dictation python), and the venv once no step
# needs sudo any more, the cached one dropped first, as its packages are others' code (PyPI's).
update_dictation() {
  local venv=$repo/plugins/accurate-dictation/venv.sh
  systemctl --user -q is-enabled nightdrive-accurate-dictation.service 2>/dev/null || return 0
  if [[ ${1:-} == python ]]; then
    "$venv" --python --check || as_root "Accurate Dictation's Python" "$venv" --python || true
    return 0
  fi
  sudo -k
  "$venv" --check && return 0
  echo "==> Accurate Dictation's Python packages"
  # No Python for it: the first part said so already, and this one would ask for the password again
  if "$venv" --python --check && "$venv"; then return 0; fi
  echo "    failed" >&2; missed+=("Accurate Dictation: $venv")
}
