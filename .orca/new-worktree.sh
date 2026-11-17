#!/bin/zsh
# Creates a worktree of this repo under .development/worktrees/<project>/<branch> and sets it up,
# <project> being the main checkout's folder name (the layout Orca uses).
#
#   .orca/new-worktree.sh <type>/AVL-<n>-<short-kebab-summary> [base]
#
# The branch is created from <base> (default: origin/main after a fetch). An existing branch is
# checked out instead. Orca creates its own worktrees in the same base path and only runs
# .orca/setup-worktree.sh.
set -eu
setopt pipefail

BRANCH_TYPES=(feat fix chore docs refactor test ci) # same list as .orca/setup-worktree.sh
WORKTREES_DIR=.development/worktrees

log() { print -r -- "new-worktree: $*"; }

if (( $# < 1 || $# > 2 )); then
  print -r -- "usage: ${0:t} <type>/AVL-<n>-<short-kebab-summary> [base]" >&2
  exit 2
fi
branch="$1"

# Unlike setup-worktree.sh this fails: the name is typed here, so it can be fixed right away.
types="(${(j:|:)BRANCH_TYPES})"
if [[ ! "$branch" =~ "^${types}/(AVL-[0-9]+-)?[a-z0-9]+(-[a-z0-9]+){1,4}$" ]]; then
  log "ERROR: '$branch' does not follow (${(j:|:)BRANCH_TYPES})/AVL-<n>-<short-kebab-summary> (2-5 words)" >&2
  exit 2
fi

MAIN="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
project="${MAIN:t}"
target="$MAIN/$WORKTREES_DIR/$project/$branch"
if [[ -e "$target" ]]; then
  log "ERROR: $target already exists" >&2
  exit 1
fi

if git -C "$MAIN" show-ref --verify --quiet "refs/heads/$branch"; then
  log "branch $branch exists, checking it out"
  git -C "$MAIN" worktree add "$target" "$branch"
else
  if (( $# == 2 )); then
    base="$2"
  else
    git -C "$MAIN" fetch --quiet origin main
    base=origin/main
  fi
  log "creating $branch from $base"
  git -C "$MAIN" worktree add --no-track -b "$branch" "$target" "$base"
fi

ORCA_WORKTREE_PATH="$target" zsh "${0:A:h}/setup-worktree.sh"
log "ready: $target"
