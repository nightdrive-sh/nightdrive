# shellcheck shell=bash disable=SC2034,SC2154
# Part of install.sh (sourced): what it changed of the user's own, and the way back. Kept in files, as an install that
# stopped halfway and was run again has changes from both runs; the end shows them and install.txt keeps them for after
# the reboot.
state=$HOME/.local/state/nightdrive
CHANGES=$state/install-changes     # LABEL<TAB>what<TAB>the command that takes it back
REPORT=$state/install.txt
# What was moved aside, a path a line: link.sh and firefox-prefs add theirs when this is set
export NIGHTDRIVE_KEPT=$state/install-kept

changed() {  # changed LABEL WHAT UNDO (a label's newest line counts)
  mkdir -p "$state"
  { grep -v "^$1"$'\t' "$CHANGES" 2>/dev/null || true; printf '%s\t%s\t%s\n' "$1" "$2" "$3"; } > "$CHANGES.tmp"
  mv "$CHANGES.tmp" "$CHANGES"
}
keep_root() {  # keep_root FILE: a system file of the user's own, copied aside before it is replaced
  local bak; bak=$1.bak-$(date +%s)
  sudo cp -a "$1" "$bak"; mkdir -p "$state"; echo "$bak" >> "$NIGHTDRIVE_KEPT"; info "yours is kept: $bak"
}
# The ones still there (one under /etc may be in a folder only root reads: listed as it is)
kept_list() {
  local f
  sort -u "$NIGHTDRIVE_KEPT" 2>/dev/null | while IFS= read -r f; do
    [[ $f != "$HOME"/* || -e $f || -L $f ]] && echo "${f/#$HOME/\~}"
  done
  return 0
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
