#!/usr/bin/env bash
# Set up Claude Code on this machine from this repo. Safe to re-run.
#
#   ./install.sh               link everything into ~/.claude and ~/.local/bin
#   ./install.sh --with-tools  also install the spec-helper and claude-memory CLIs (needs uv)
#
# Files are symlinked, so `git pull` updates them in place: keep this folder.
# Anything already in the way is moved to ~/.claude/backups/, never deleted.
# Works with the Bash 3.2 that ships with macOS.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd -P)"
CLAUDE_DIR="${CLAUDE_HOME:-$HOME/.claude}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
BACKUP="$CLAUDE_DIR/backups/install-$(date +%Y%m%d-%H%M%S)-$$"
WITH_TOOLS=false
linked=0
moved=0

case "${1:-}" in
  "") ;;
  --with-tools) WITH_TOOLS=true ;;
  -h | --help)
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  *)
    echo "unknown option: $1 (try --help)" >&2
    exit 2
    ;;
esac

mkdir -p "$CLAUDE_DIR" "$BIN_DIR"
if [ "$REPO" = "$(cd "$CLAUDE_DIR" && pwd -P)" ]; then
  echo "error: this repo is cloned at $CLAUDE_DIR itself. Clone it elsewhere, e.g. ~/claudefiles." >&2
  exit 1
fi

set_aside() { # set_aside <path> <name inside backup>
  mkdir -p "$(dirname "$BACKUP/$2")"
  mv "$1" "$BACKUP/$2"
  moved=$((moved + 1))
}

link() { # link <source> <destination> <name inside backup>
  if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then
    return
  fi
  if [ -e "$2" ] || [ -L "$2" ]; then
    set_aside "$2" "$3"
  fi
  ln -s "$1" "$2"
  linked=$((linked + 1))
}

link_children() { # link_children <repo dir> <destination dir> <backup dir>
  mkdir -p "$2"
  # An older setup may have linked the whole directory into this repo. Linking
  # through it would displace the repo's own files, so drop that link first.
  case "$(cd "$2" && pwd -P)/" in
    "$REPO"/*)
      if [ ! -L "$2" ]; then
        echo "error: $2 resolves inside this repo; remove the parent symlink and re-run" >&2
        exit 1
      fi
      set_aside "$2" "$3.link"
      mkdir -p "$2"
      ;;
  esac
  for item in "$REPO/$1"/*; do
    [ -e "$item" ] || continue
    link "$item" "$2/$(basename "$item")" "$3/$(basename "$item")"
  done
}

for dir in agents skills commands hooks sounds scripts/hooks rules/common; do
  link_children "$dir" "$CLAUDE_DIR/$dir" "$dir"
done
link_children bin "$BIN_DIR" local-bin
link "$REPO/CLAUDE.md" "$CLAUDE_DIR/CLAUDE.md" CLAUDE.md

# settings.json is copied, not linked: Claude Code writes machine-specific values to it.
wanted="$(mktemp)"
trap 'rm -f "$wanted"' EXIT
if [ "$(uname -s)" = Darwin ]; then
  cp "$REPO/settings.json" "$wanted"
else
  sed 's/afplay/aplay/g' "$REPO/settings.json" > "$wanted"
fi
settings="$CLAUDE_DIR/settings.json"
if [ ! -e "$settings" ]; then
  cp "$wanted" "$settings"
  echo "settings: created"
elif ! command -v jq > /dev/null 2>&1; then
  echo "settings: NOT merged, install jq and re-run" >&2
elif ! jq -e 'type == "object"' "$settings" > /dev/null 2>&1; then
  echo "settings: NOT merged, $settings is not valid JSON (left untouched)" >&2
else
  merged="$(jq -s '.[0] * .[1]' "$wanted" "$settings")" # values already on this machine win
  if [ "$merged" != "$(jq . "$settings")" ]; then
    mkdir -p "$BACKUP"
    cp "$settings" "$BACKUP/settings.json"
    printf '%s\n' "$merged" > "$settings"
    echo "settings: merged. Values already on this machine won, including whole lists"
    echo "  (permissions, hooks for the same event). Compare with $REPO/settings.json."
  else
    echo "settings: up to date"
  fi
fi

if [ "$WITH_TOOLS" = true ]; then
  if command -v uv > /dev/null 2>&1; then
    uv tool install -e "$REPO/packages/spec-helper"
    uv tool install -e "$REPO/packages/claude-memory"
  else
    echo "tools: skipped, uv is missing (https://docs.astral.sh/uv/)" >&2
  fi
fi

echo "linked $linked item(s) into $CLAUDE_DIR and $BIN_DIR"
[ "$moved" -eq 0 ] || echo "moved $moved existing item(s) to $BACKUP"
for tool in git node jq gh tmux; do
  command -v "$tool" > /dev/null 2>&1 || echo "missing tool: $tool"
done
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "add this to your shell profile: export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
if ! command -v spec-helper > /dev/null 2>&1 || ! command -v cm-memory-setup > /dev/null 2>&1; then
  echo "optional: the cm-* memory skills and mine.* spec workflow need ./install.sh --with-tools"
fi
echo "Done. Restart Claude Code."
