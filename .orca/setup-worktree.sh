#!/bin/zsh
# Setup for a new worktree of this repo: copies the local-only files of the main checkout and
# installs the toolchain. Orca runs it through `bash -lc` with ORCA_WORKTREE_PATH set;
# .orca/new-worktree.sh runs it after `git worktree add`; run by hand from inside a worktree it
# works the same.
#
# Only content that is NOT tracked in the main checkout is copied, and nothing already present in
# the worktree is overwritten: the worktree holds the tracked files of its own branch, while
# the main checkout may be on another branch or behind.
set -eu
setopt pipefail

# ---- per-repo configuration -----------------------------------------------------------------
# Local-only paths (gitignored or git-excluded) every worktree needs: specs/plans and the learning
# guide (docs/), env files, the Conductor local settings and the Claude config.
LOCAL_PATHS=(docs dotenvs .claude .envrc.local)
# Root dot files copied too (.env, .env.dev, ...)
LOCAL_GLOBS=('.env' '.env.*')
BRANCH_TYPES=(feat fix chore docs refactor test ci) # same list as the Conductor rename_branch prompt
# ---------------------------------------------------------------------------------------------

log() { print -r -- "setup-worktree: $*"; }

# Orca's setup shell does not guarantee the cwd; pin it to the worktree when Orca says which one.
[[ -n "${ORCA_WORKTREE_PATH:-}" ]] && cd "$ORCA_WORKTREE_PATH"
WS="$(git rev-parse --show-toplevel)"
cd "$WS"

# The main checkout is resolved from git, so the script works the same when run by hand.
MAIN="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
if [[ "$MAIN" == "$WS" ]]; then
  log "running inside the main checkout, nothing to copy"
  exit 0
fi

log "$WS (branch $(git branch --show-current)) <- $MAIN"
tracked_before="$(git status --porcelain --untracked-files=no)"

# Copy every file of the given paths that is untracked in the main checkout (ignored ones included)
# and absent from the worktree. Prints one line per top-level path.
paths=($LOCAL_PATHS)
for g in $LOCAL_GLOBS; do
  for f in "$MAIN"/${~g}(N); do paths+=("${f:t}"); done
done
existing=()
for p in $paths; do
  [[ -e "$MAIN/$p" ]] && existing+=("$p")
done
typeset -A per_top
if (( ${#existing} )); then
  # `ls-files --others` without --exclude-standard = every untracked file, ignored ones included
  local_only=("${(@0)$(git -C "$MAIN" ls-files -z --others -- $existing ':(exclude).claude/worktrees' ':(exclude)**/.DS_Store')}")
  for rel in $local_only; do
    [[ -n "$rel" && ! -e "$rel" && ! -L "$rel" ]] || continue
    mkdir -p "${rel:h}"
    if [[ -L "$MAIN/$rel" ]]; then
      ln -s "$(readlink "$MAIN/$rel")" "$rel"
    else
      cp -p "$MAIN/$rel" "$rel"
    fi
    top="${rel%%/*}"
    [[ "$top" != "$rel" ]] && top="$top/"
    per_top[$top]=$(( ${per_top[$top]:-0} + 1 ))
  done
fi
for top in ${(ko)per_top}; do log "$top -> ${per_top[$top]} file(s) copied"; done
(( ${#per_top} )) || log "nothing new to copy"

# Guard — the copy must never have touched a tracked file
if [[ "$(git status --porcelain --untracked-files=no)" != "$tracked_before" ]]; then
  log "ERROR: the copy changed tracked files:" >&2
  git status --porcelain --untracked-files=no >&2
  exit 1
fi

# Toolchain — same steps as the Conductor setup script. The pre-commit hook is not installed:
# it lives in the shared git dir and pins the installing venv, which dies with the worktree.
if [[ -f mise.toml ]]; then
  mise trust --quiet
  mise install
fi
[[ -f pyproject.toml ]] && mise exec -- uv sync --all-groups
if [[ -f .envrc ]] && command -v direnv >/dev/null; then
  direnv allow .
fi

# Branch naming: <type>/AVL-<n>-<short-kebab-summary>, or <type>/<summary> without a ticket.
# Warn, never fail.
branch="$(git branch --show-current)"
types="(${(j:|:)BRANCH_TYPES})"
if [[ ! "$branch" =~ "^${types}/(AVL-[0-9]+-)?[a-z0-9]+(-[a-z0-9]+){1,4}$" ]]; then
  log "WARNING: branch '$branch' does not follow (${(j:|:)BRANCH_TYPES})/AVL-<n>-<short-kebab-summary>" >&2
  log "  rename it from the worktree: git branch -m <type>/AVL-<n>-<short-kebab-summary>" >&2
fi

log "done"
