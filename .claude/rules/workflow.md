# Working agreements

These rules apply to every session in this repo.

- **Never commit, push or open a PR unless the owner explicitly asks.** Implementing a change is not
  permission to commit it.
- **Stage explicit paths** (`git add infra/ tests/ ...`), never `git add -A` or `git add .`. Never
  stage `docs/`, `dotenvs/`, `.envrc.local` or `cdk.out/`.
- **Never deploy.** `make deploy-dev` runs only when the owner asks in this conversation;
  `make deploy-prod` and `make deploy-github-stack-*` are run by the owner, never by Claude. Merging to
  `main` deploys dev and pushing a `v*.*.*` tag deploys prod: Claude does neither. `make diff-dev` and
  `make diff-prod` are read-only and allowed.
- **Tests wait for approval.** Stop once the production change passes `make typecheck` and
  `make synth` and its `cdk diff` is shown; write tests only after the owner approves that diff
  (`generate-infra-tests`).
- **Everything written into GitHub is in English**: PR titles and descriptions, comments, issues,
  commit messages, even when the conversation is in Spanish.
- **Stop before anything destructive or outward-facing** that the owner did not ask for: a deploy, a
  resource replacement or deletion in a `cdk diff`, a change to a published SSM parameter, a force
  push.
