#!/bin/bash
# Prints the ids (foo.desktop) of desktop entries whose program isn't there: TryExec, or else Exec's first word, not
# found as an absolute path or on PATH. The Launcher leaves them out of Apps: an entry outlives its package when it is
# a local copy or a link (an overlay's ~/.local/share/applications/*.desktop), and DesktopEntries doesn't check TryExec.
# An entry in an earlier directory hides the same id further on, as in DesktopEntries (XDG order).
dirs="${XDG_DATA_HOME:-$HOME/.local/share}:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
# Hyprland's PATH may lack ~/.local/bin, but an entry may still name a program there
PATH="$PATH:$HOME/.local/bin"
seen=" "
IFS=: read -ra dirlist <<< "$dirs"
for d in "${dirlist[@]}"; do
  [ -d "$d/applications" ] || continue
  while IFS= read -r f; do
    id=$(printf %s "${f#"$d/applications/"}" | tr / -)
    case "$seen" in *" $id "*) continue ;; esac
    seen="$seen$id "
    # The desktop-entry spec's rules: a value's own escapes first (\s, \\ …), then Exec's quoting, where a program
    # with a space is "quoted" and \" \` \$ \\ inside stand for the character (Exec="/opt/My Apps/tool" %U)
    prog=$(awk -F= '
      function unescape(s,   o, i, c, n) {
        o = ""
        for (i = 1; i <= length(s); i++) {
          c = substr(s, i, 1)
          if (c == "\\" && i < length(s)) {
            n = substr(s, ++i, 1)
            c = n == "s" ? " " : n == "t" ? "\t" : n == "n" ? "\n" : n == "r" ? "\r" : n == "\\" ? "\\" : "\\" n
          }
          o = o c
        }
        return o
      }
      function first(s,   o, i, c, w) {
        sub(/^[ \t]+/, "", s)
        if (substr(s, 1, 1) != "\"") { split(s, w, /[ \t]+/); return w[1] }
        o = ""
        for (i = 2; i <= length(s); i++) {
          c = substr(s, i, 1)
          if (c == "\\") c = substr(s, ++i, 1)
          else if (c == "\"") break
          o = o c
        }
        return o
      }
      /^\[/ { if (seen) exit; seen = 1; next }
      $1 == "TryExec" && !t { t = unescape(substr($0, 9)) }
      $1 == "Exec" && !e { e = unescape(substr($0, 6)) }
      END { print (t != "" ? t : first(e)) }
    ' "$f")
    # env VAR=… prog and the like: not worth parsing, so such an entry stays
    case "$prog" in ""|env) continue ;; esac
    command -v "$prog" >/dev/null 2>&1 || echo "$id"
  done < <(find "$d/applications" -name '*.desktop' 2>/dev/null)
done
