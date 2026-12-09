# shellcheck shell=bash disable=SC2034,SC2154
# Part of install.sh (sourced): what it changed of the user's own, and the way back. Kept in files, as an install that
# stopped halfway and was run again has changes from both runs; the end shows them and install.txt keeps them for after
# the reboot.
state=$HOME/.local/state/nightdrive
CHANGES=$state/install-changes     # LABEL<TAB>what<TAB>the command that takes it back
REPORT=$state/install.txt
# What was moved aside, a path a line: link.sh, firefox-prefs and libinput-quirks add theirs when this is set
export NIGHTDRIVE_KEPT=$state/install-kept

changed() {  # changed LABEL WHAT UNDO (a label's newest line counts)
  mkdir -p "$state"
  { grep -v "^$1"$'\t' "$CHANGES" 2>/dev/null || true; printf '%s\t%s\t%s\n' "$1" "$2" "$3"; } > "$CHANGES.tmp"
  mv "$CHANGES.tmp" "$CHANGES"
}
# A run after one that finished (setup.json has its welcome, written at the end) starts the list again: otherwise a run
# months later listed the first one's changes as its own. One cut off halfway keeps it, for the run that completes it.
fresh_changes() {
  grep -qs '"welcome"' "$state/setup.json" && rm -f "$CHANGES"
  return 0
}
# The ones still there (one under /etc may be in a folder only root reads: listed as it is)
kept_list() {
  local f
  sort -u "$NIGHTDRIVE_KEPT" 2>/dev/null | while IFS= read -r f; do
    [[ $f != "$HOME"/* || -e $f || -L $f ]] && echo "${f/#$HOME/\~}"
  done
  return 0
}

# GTK's fonts, icons and window buttons are set for every desktop (setup-user.sh), GNOME's and KDE's sessions too: what
# they were is written down before the first time, as a script that puts them back.
GTK_BACK=$state/gtk-before-install.sh
save_gtk() {
  [[ ! -e $GTK_BACK ]] && ! grep -qs '"welcome"' "$state/setup.json" || return 0
  local v f s k val had=$other_dm
  mkdir -p "$state"
  compgen -G "$HOME/.config/gtk-[34].0/settings.ini" >/dev/null && had=1
  {
    echo "#!/bin/bash"
    echo "# GTK's settings as they were before Nightdrive: run this to put them back"
    for v in 3.0 4.0; do
      f=$HOME/.config/gtk-$v/settings.ini
      if [[ -f $f ]]; then printf 'base64 -d > %q <<<%s\n' "$f" "$(base64 -w0 "$f")"; else printf 'rm -f %q\n' "$f"; fi
    done
    while read -r s k; do
      val=$(gsettings get "$s" "$k" 2>/dev/null) && printf 'gsettings set %s %s %q\n' "$s" "$k" "$val"
    done <<'KEYS'
org.gnome.desktop.interface icon-theme
org.gnome.desktop.interface gtk-theme
org.gnome.desktop.interface color-scheme
org.gnome.desktop.interface font-name
org.gnome.desktop.interface document-font-name
org.gnome.desktop.interface monospace-font-name
org.gnome.desktop.wm.preferences button-layout
org.gnome.desktop.sound theme-name
KEYS
  } > "$GTK_BACK" || true
  chmod +x "$GTK_BACK"
  # A Minimal Fedora had no GTK apps to look different
  (( !had )) || changed "GTK apps" "Nightdrive's fonts, icons and dark colours" "${GTK_BACK/#$HOME/\~}"
}

show_changes() {
  local label what undo kept
  if [[ -s $CHANGES ]]; then
    title "What changed, and the way back"
    while IFS=$'\t' read -r label what undo; do
      row "$label" "$what"
      printf '  %-12s %s%s%s\n' "" "$c_dim" "$undo" "$c_0"
    done < "$CHANGES"
  fi
  kept=$(kept_list)
  if [[ -n $kept ]]; then
    title "Your own settings, moved aside for Nightdrive's (nothing was deleted)"
    sed 's/^/  /' <<<"$kept"
  fi
}
save_report() {
  mkdir -p "$state"
  ( colours off; cols=100; echo "Nightdrive's install, $(date '+%F %H:%M')"; show_changes ) > "$REPORT"
}
