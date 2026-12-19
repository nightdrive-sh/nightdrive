# shellcheck shell=bash
# shellcheck disable=SC2154  # repo is bin/nightdrive's, which sources this file
# Part of the nightdrive command (sourced by bin/nightdrive): `nightdrive demo [NAME]`, the web demos in docs/demos
# (docs/demos/README.md). Each is a folder with an index.html; its <title> is its line in the list. They open straight
# from the file: the desk's kit is plain CSS and a classic script, so no server is needed.

demo_dir() { echo "$repo/docs/demos"; }

# The demos, one a line: the name, a tab, the page's title. kit isn't one: it is what they are built on.
demo_list() {
  local d name title
  for d in "$(demo_dir)"/*/; do
    name=$(basename "$d")
    [[ $name == kit || ! -f $d/index.html ]] && continue
    title=$(sed -n 's:.*<title>\(.*\)</title>.*:\1:p' "$d/index.html" | head -1)
    printf '%s\t%s\n' "$name" "$title"
  done
}

# demo [NAME] [--print]: no name lists them; a name opens it in the browser, --print gives its address instead
demo() {
  local a name="" print=0 page
  for a in "$@"; do
    case $a in
      --print) print=1 ;;
      -*) echo "nightdrive demo: unknown option $a" >&2; return 2 ;;
      *) name=$a ;;
    esac
  done
  if [[ -z $name ]]; then
    if [[ -t 1 ]]; then demo_list | column -t -s $'\t'; else demo_list; fi
    return
  fi
  page="$(demo_dir)/$name/index.html"
  if [[ $name == */* || $name == kit || ! -f $page ]]; then
    echo "nightdrive demo: no demo called $name (nightdrive demo lists them)" >&2
    return 1
  fi
  if (( print )); then echo "file://$page"; return; fi
  # The browser stays after this shell: setsid, so closing the terminal doesn't close it
  setsid -f xdg-open "file://$page" >/dev/null 2>&1
}
