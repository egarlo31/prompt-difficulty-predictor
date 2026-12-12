#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/bin/predictor
dest_dir=${PDP_BIN_DIR:-"$HOME/.local/bin"}
dest=$dest_dir/predictor
[ -f "$src" ] || { printf 'Launcher not found: %s\n' "$src" >&2; exit 1; }
mkdir -p "$dest_dir"
if [ -L "$dest" ]; then
    printf 'Refusing to overwrite a symbolic link: %s\n' "$dest" >&2; exit 1
fi
if [ -e "$dest" ] && ! grep -q '^# Prompt Difficulty Predictor launcher (managed installation)$' "$dest"; then
    printf 'Refusing to overwrite an unrelated command: %s\n' "$dest" >&2; exit 1
fi
if [ -f "$dest" ] && cmp -s "$src" "$dest"; then
    chmod +x "$dest"
    printf 'Launcher already installed: %s\n' "$dest"
else
    install -m 755 "$src" "$dest"
    printf 'Installed: %s\n' "$dest"
fi
case ":$PATH:" in *":$dest_dir:"*) printf 'Run: predictor\n' ;; *)
    printf '\nAdd this directory to PATH (replace the path if you chose a custom PDP_BIN_DIR):\n'
    printf '  export PATH="%s:$PATH"\n' "$dest_dir"
    printf 'For zsh, add that line to ~/.zshrc; for bash, add it to ~/.bashrc or ~/.bash_profile.\n'
    printf 'No shell configuration has been changed.\n' ;;
esac
