#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/bin/predictor
[ -f "$src" ] || { printf 'Launcher not found: %s\n' "$src" >&2; exit 1; }

suitable() {
    [ -d "$1" ] && [ -w "$1" ] || return 1
    [ ! -L "$1/predictor" ] || return 1
    [ ! -e "$1/predictor" ] || grep -q '^# Prompt Difficulty Predictor launcher (managed installation)$' "$1/predictor"
}
if [ -n "${PDP_BIN_DIR:-}" ]; then
    dest_dir=$PDP_BIN_DIR
    [ -d "$dest_dir" ] || mkdir -p "$dest_dir" 2>/dev/null || { printf 'Cannot create %s\n' "$dest_dir" >&2; exit 1; }
else
    dest_dir=''
    # Prefer user-local, then Homebrew and /usr/local when they are in PATH.
    for candidate in "$HOME/.local/bin" /opt/homebrew/bin /usr/local/bin; do
        case ":$PATH:" in *":$candidate:"*) if suitable "$candidate"; then dest_dir=$candidate; break; fi ;; esac
    done
    if [ -z "$dest_dir" ]; then
        oldifs=$IFS; IFS=:
        for candidate in $PATH; do
            case "$candidate" in /*) if suitable "$candidate"; then dest_dir=$candidate; break; fi ;; esac
        done
        IFS=$oldifs
    fi
    if [ -z "$dest_dir" ]; then
        # A standard system directory in PATH may require administrator access.
        for candidate in /opt/homebrew/bin /usr/local/bin; do
            case ":$PATH:" in *":$candidate:"*) [ -d "$candidate" ] && { dest_dir=$candidate; break; } ;; esac
        done
    fi
    if [ -z "$dest_dir" ]; then dest_dir="$HOME/.local/bin"; mkdir -p "$dest_dir"; fi
fi
dest=$dest_dir/predictor
src_dir=$(CDPATH= cd -- "$(dirname -- "$src")" && pwd -P)
target_dir=$(CDPATH= cd -- "$dest_dir" && pwd -P)
[ "$src_dir" != "$target_dir" ] || { printf 'Refusing to overwrite the source launcher in %s\n' "$src_dir" >&2; exit 1; }
[ ! -L "$dest" ] || { printf 'Refusing to overwrite a symbolic link: %s\n' "$dest" >&2; exit 1; }
if [ -e "$dest" ] && ! grep -q '^# Prompt Difficulty Predictor launcher (managed installation)$' "$dest"; then
    printf 'Refusing to overwrite an unrelated command: %s\n' "$dest" >&2; exit 1
fi
tmp=$(mktemp "${TMPDIR:-/tmp}/pdp-install.XXXXXX")
trap 'rm -f "$tmp"' EXIT HUP INT TERM
cat "$src" > "$tmp"
printf '\n# PDP_INSTALLED_LAUNCHER\n' >> "$tmp"
if [ -f "$dest" ] && cmp -s "$tmp" "$dest" && [ -x "$dest" ]; then
    printf 'Launcher already installed: %s\n' "$dest"
else
    if [ -w "$dest_dir" ] && { [ ! -e "$dest" ] || [ -w "$dest" ]; }; then
        install -m 755 "$tmp" "$dest"
    else
        command -v sudo >/dev/null 2>&1 || { printf 'Administrator access is required to install to %s; choose a writable PDP_BIN_DIR.\n' "$dest_dir" >&2; exit 1; }
        printf 'Administrator access is required to install to %s.\n' "$dest_dir"
        sudo install -m 755 "$tmp" "$dest"
    fi
    printf 'Installed: %s\n' "$dest"
fi
case ":$PATH:" in *":$dest_dir:"*) printf 'Run: predictor\n' ;; *)
    printf 'The directory is not in PATH. For this shell, run: export PATH="%s:$PATH"\n' "$dest_dir"
    printf 'No shell configuration was changed.\n' ;; esac
