# shellcheck shell=bash
# shellcheck disable=SC2034,SC2154  # LIB and WAIT_S are picker-setup's, which sources this file and reads the paths below
# Part of picker-setup (sourced by it): what `files picker` puts in place on this machine so that xdg-desktop-portal
# takes Files for its FileChooser, and whether the portal works with it. None of it starts the portal again but
# restart_portal, and put_back, which needs it. The choice, on or off, isn't here: picker-choice.sh.

SYSTEM_PORTALS=${PICKER_SYSTEM_PORTALS:-/usr/share/xdg-desktop-portal}   # the tests point it at a folder of their own
data=${XDG_DATA_HOME:-$HOME/.local/share}
config=${XDG_CONFIG_HOME:-$HOME/.config}
state=${XDG_STATE_HOME:-$HOME/.local/state}
PORTALS=$data/nightdrive/portals
OFF=$data/nightdrive/picker-off      # portal.py's OFF_FLAG: the same path
FAILED=$state/nightdrive/picker-failed      # what the portal didn't work with here (signature), so a login doesn't try it again
DROPIN=$config/systemd/user/xdg-desktop-portal.service.d/nightdrive-picker.conf
NAME=org.freedesktop.impl.portal.desktop.nightdrive
SERVICE=$data/dbus-1/services/$NAME.service
UNIT=xdg-desktop-portal.service
DIES_S=5
CONF_DIRS=("$config/xdg-desktop-portal" /etc/xdg-desktop-portal "$SYSTEM_PORTALS")     # in the portal's own order

installed() { [[ -f $DROPIN && -f $PORTALS/nightdrive.portal ]]; }

portal_pid() {
  local pid
  pid=$(systemctl --user show "$UNIT" -p MainPID --value 2>/dev/null) || true
  [[ ${pid:-0} != 0 ]] && echo "$pid"
}

# Whether the portal as it runs has our folder, not only its unit: the drop-in counts once it has started again
running() {
  local pid
  pid=$(portal_pid) || return 1
  tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | grep -qx "XDG_DESKTOP_PORTAL_DIR=$PORTALS"
}

# The file a desktop's choice of backends comes from without our folder, as the portal looks for it: in each folder the
# desktop's own, then the one for all. Nothing when there is none
conf_of() {      # DESKTOP, or "" for the one for all alone
  local d
  for d in "${CONF_DIRS[@]}"; do
    [[ -n $1 && -f $d/$1-portals.conf ]] && { echo "$d/$1-portals.conf"; return; }
    [[ -f $d/portals.conf ]] && { echo "$d/portals.conf"; return; }
  done
  return 0
}

# Hyprland's with FileChooser ours: gtk after it, should nightdrive.portal be gone
hyprland_conf() {
  local f
  f=$(conf_of hyprland)
  if [[ -n $f ]]; then cat "$f"; else printf '[preferred]\ndefault=hyprland;gtk\n'; fi | awk '
    /^org\.freedesktop\.impl\.portal\.FileChooser[ \t]*=/ { next }
    { print }
    /^\[preferred\]/ && !done { print "org.freedesktop.impl.portal.FileChooser=nightdrive;gtk"; done = 1 }
    END { if (!done) { print "[preferred]"; print "org.freedesktop.impl.portal.FileChooser=nightdrive;gtk" } }'
}

# The portal's folder, made whole in $1
make_folder() {
  local p d f name
  for p in "$SYSTEM_PORTALS"/portals/*.portal; do
    [[ -e $p ]] && ln -s "$p" "$1/"
  done
  printf '[portal]\nDBusName=%s\nInterfaces=org.freedesktop.impl.portal.FileChooser;\n' "$NAME" > "$1/nightdrive.portal"
  # The drop-in counts in every session of the user's, and with it the portal reads no other folder: another desktop
  # (Plasma beside Nightdrive) finds its own choice here as it was, or its file windows and screen sharing would go
  for d in "${CONF_DIRS[@]}"; do
    for f in "$d"/*-portals.conf; do
      [[ -f $f ]] || continue
      name=${f##*/} name=${name%-portals.conf}
      ln -sfn "$(conf_of "$name")" "$1/$name-portals.conf"
    done
  done
  f=$(conf_of "")
  [[ -z $f ]] || ln -s "$f" "$1/portals.conf"
  rm -f "$1/hyprland-portals.conf"      # a link to the system's until here: never written through
  hyprland_conf > "$1/hyprland-portals.conf"
}

put_text() {      # FILE TEXT: written when it differs (exit 0), 1 when it was so already
  [[ -f $1 && $(cat "$1") == "$2" ]] && return 1
  mkdir -p "${1%/*}" && printf '%s\n' "$2" > "$1.tmp" && mv -f "$1.tmp" "$1"
}

# Everything in place, as this machine's portal packages are now: a backend installed since gets its link, one removed
# loses it. The portal that runs keeps what it started with. Written only where something differs
place() {
  local new=$PORTALS.new changed=0
  rm -rf "$new" && mkdir -p "$new" && make_folder "$new" || return 1
  if diff -rq --no-dereference "$new" "$PORTALS" >/dev/null 2>&1; then
    rm -rf "$new"
  else
    rm -rf "$PORTALS" && mv -T "$new" "$PORTALS" || return 1
  fi
  put_text "$SERVICE" "[D-BUS Service]
Name=$NAME
Exec=/usr/bin/python3 $LIB/portal.py" && changed=1
  # Last: it names the folder, which is whole by now
  put_text "$DROPIN" "# Files as the Open and Save window (files picker; its remove takes this away)
[Service]
Environment=XDG_DESKTOP_PORTAL_DIR=$PORTALS" && changed=1
  (( changed )) && reload_units
  return 0
}

take_away() {
  rm -rf "$PORTALS" "$PORTALS.new" "$DROPIN" "$SERVICE" "$OFF"
  rmdir "$(dirname "$DROPIN")" 2>/dev/null || true
}

# systemd reads the drop-in, and the bus the backend's service: a services folder made during the session isn't watched
reload_units() {
  systemctl --user daemon-reload 2>/dev/null || true
  timeout 5 gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
    -m org.freedesktop.DBus.ReloadConfig >/dev/null 2>&1 || true
}

restart_portal() {
  reload_units
  # One that died at each start is past systemd's limit by now (guard asked for it again and again)
  systemctl --user reset-failed "$UNIT" 2>/dev/null || true
  systemctl --user restart "$UNIT"
}

# By the bus's word of who has the name, never by a command line another checkout's shares. It starts again when asked
stop_backend() {
  local pid
  pid=$(timeout 5 gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
    -m org.freedesktop.DBus.GetConnectionUnixProcessID "$NAME" 2>/dev/null | grep -oE '[0-9]+' | tail -1) || true
  if [[ ${pid:-0} != 0 ]]; then kill "$pid" 2>/dev/null || true; fi
}

offers() {      # BUS-NAME INTERFACE: asking starts it when it doesn't run
  timeout 10 gdbus introspect --session -d "$1" -o /org/freedesktop/portal/desktop 2>/dev/null | grep -q "interface $2"
}

# Whether the portal on the session bus offers FileChooser (it does only with a backend for it), asked for as long as
# SECONDS. One that died at each start isn't waited for: past a few seconds, systemd's word that it failed is enough
has_chooser() {      # SECONDS
  local t0=$SECONDS
  while :; do
    offers org.freedesktop.portal.Desktop org.freedesktop.portal.FileChooser && return 0
    (( SECONDS - t0 >= $1 )) && return 1
    (( SECONDS - t0 >= DIES_S )) && systemctl --user -q is-failed "$UNIT" && return 1
    sleep 0.2
  done
}

# …and Files' backend behind it starts and answers: the portal offers FileChooser without asking it, so with a backend
# that can't start (no PyGObject) an app's Save would only fail
works() {      # SECONDS
  local _
  has_chooser "$1" || return 1
  for _ in 1 2 3; do
    offers "$NAME" org.freedesktop.impl.portal.FileChooser && return 0
    sleep 0.5
  done
  return 1
}

# What a failure depends on: the portal, its backends, PyGObject and this code. When one of them changes, a login tries again
signature() {
  { stat -c '%Y %s' /usr/libexec/xdg-desktop-portal
    ls "$SYSTEM_PORTALS/portals"
    rpm -q python3 python3-gobject
    cat "$LIB/picker-files.sh" "$LIB/portal.py" "$LIB"/pick*.py; } 2>/dev/null | cksum
}
failed() { [[ -f $FAILED && $(cat "$FAILED") == "$(signature)" ]]; }

# The portal as it was before Files, after works() said no. Remembered as failed only when the portal works again without
# ours: else the fault was its own
put_back() {
  take_away
  restart_portal || true
  if has_chooser "$WAIT_S"; then mkdir -p "${FAILED%/*}" && signature > "$FAILED"; fi
}
