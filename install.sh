#!/usr/bin/env bash
# Agent Skill Packs installer: copies one or more packs of skills into an agent's skills folder.
# Usage: install.sh <pack...|all> [--agent NAME|all] [--dir PATH] [--force] [--list]
set -euo pipefail

REPO="${SKILL_PACKS_REPO:-Harshupadhyay-10/agent-skill-packs}"
REF="${SKILL_PACKS_REF:-main}"

usage() {
  cat <<EOF
Install agent skill packs from https://github.com/$REPO

Usage: install.sh <pack...|all> [options]

Options:
  --agent NAME   claude (default), codex, cursor, gemini, opencode, copilot, agents, or all
  --dir PATH     install into PATH instead of an agent folder
  --force        replace skills that already exist (default: skip them)
  --list         list available packs and exit
  -h, --help     show this help

Examples:
  install.sh design
  install.sh design animation --agent codex
  install.sh all --agent all
EOF
}

agent_dir() {
  case "$1" in
    claude)   echo "$HOME/.claude/skills" ;;
    codex)    echo "${CODEX_HOME:-$HOME/.codex}/skills" ;;
    cursor)   echo "$HOME/.cursor/skills" ;;
    gemini)   echo "$HOME/.gemini/skills" ;;
    opencode) echo "${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills" ;;
    copilot)  echo "$HOME/.copilot/skills" ;;
    agents)   echo "$HOME/.agents/skills" ;;
    *) echo "unknown agent: $1 (see --help)" >&2; exit 1 ;;
  esac
}
ALL_AGENTS="claude codex cursor gemini opencode copilot agents"

packs=() agent=claude dir="" force=0 list=0
while [ $# -gt 0 ]; do
  case "$1" in
    --agent) agent="${2:?--agent needs a value}"; shift 2 ;;
    --dir)   dir="${2:?--dir needs a value}"; shift 2 ;;
    --force) force=1; shift ;;
    --list)  list=1; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) echo "unknown option: $1" >&2; usage >&2; exit 1 ;;
    *) packs+=("$1"); shift ;;
  esac
done

# Source: a local checkout (SKILL_PACKS_SRC, for development) or the GitHub tarball.
if [ -n "${SKILL_PACKS_SRC:-}" ]; then
  src="$SKILL_PACKS_SRC"
else
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  echo "↓ downloading $REPO@$REF"
  curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$REF" | tar -xz -C "$tmp"
  src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -1)"
fi
[ -d "$src/plugins" ] || { echo "no plugins/ folder in $src" >&2; exit 1; }

available=()
for p in "$src"/plugins/*/skills; do available+=("$(basename "$(dirname "$p")")"); done

if [ "$list" = 1 ] || [ ${#packs[@]} -eq 0 ]; then
  echo "Available packs:"
  for p in "${available[@]}"; do
    printf "  %-14s %3s skills\n" "$p" "$(find "$src/plugins/$p/skills" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')"
  done
  [ ${#packs[@]} -eq 0 ] && [ "$list" = 0 ] && { echo; usage; exit 1; }
  exit 0
fi

if [ "${packs[0]}" = all ]; then packs=("${available[@]}"); fi
for p in "${packs[@]}"; do
  [ -d "$src/plugins/$p/skills" ] || { echo "unknown pack: $p (try --list)" >&2; exit 1; }
done

targets=()
if [ -n "$dir" ]; then targets=("$dir")
elif [ "$agent" = all ]; then for a in $ALL_AGENTS; do targets+=("$(agent_dir "$a")"); done
else targets=("$(agent_dir "$agent")"); fi

for target in "${targets[@]}"; do
  mkdir -p "$target"
  added=0 skipped=0
  for p in "${packs[@]}"; do
    for skill in "$src/plugins/$p/skills"/*/; do
      name="$(basename "$skill")"
      if [ -e "$target/$name" ] && [ "$force" = 0 ]; then
        skipped=$((skipped + 1)); continue
      fi
      rm -rf "${target:?}/$name"
      cp -R "$skill" "$target/$name"
      added=$((added + 1))
    done
  done
  case "$target" in "$HOME"/*) shown="~${target#"$HOME"}" ;; *) shown="$target" ;; esac
  echo "✓ $shown: $added installed, $skipped already present (use --force to replace)"
done
echo "Restart your agent to load the new skills."
