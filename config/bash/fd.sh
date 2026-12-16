# fd behind fzf: Ctrl+T and Alt+C list with fd (fast, honours .gitignore, shows dotfiles but not .git). --follow, as
# fzf's own walker does: link.sh makes ~/.config/hypr and the rest symlinks, which fd would otherwise not enter.
# history.sh and zz-blesh.sh bind the keys; fzf reads these variables when a key is pressed, so the order doesn't matter.
if command -v fd >/dev/null 2>&1; then
  export FZF_DEFAULT_COMMAND='fd --type f --hidden --follow --exclude .git'
  export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
  export FZF_ALT_C_COMMAND='fd --type d --hidden --follow --exclude .git'
fi
