---
paths:
  - ".github/**"
---

# GitHub workflows

- AWS only through the roles of `GithubAccessBffSubscriptions-<env-slug>`, assumed with
  `aws-actions/configure-aws-credentials` and the role ARN written literally. Never access keys or
  secrets.
- Only the production deploy job declares an environment, `environment: production`: it waits for the
  owner's approval and accepts only `v*.*.*` tags. GitHub then puts `environment:production` in the OIDC
  subject instead of `ref:…`, so the production role trusts that subject and the owner's actor ID, never
  a ref. The tag check lives in GitHub: the environment's `v*.*.*` tag policy and the `release-tags`
  ruleset. _Prevent self-review_ stays off, because the owner both pushes the tag and approves it. No
  role trusts any other environment, so no other job declares one. The gates: dev deploys from `main`,
  prod from a `v*.*.*` tag pushed by the owner and approved in `production`, pull requests only read
  templates.
- Least privilege: at most `contents: read` at workflow level; `id-token: write` only on the job that
  assumes a role.
- Every `uses:` pinned to a full commit SHA with the version as a comment
  (`actions/checkout@<sha> # v7.0.1`); Dependabot proposes the bumps. `actions/checkout` sets
  `persist-credentials: false`.
- CI deploys with `--require-approval destructive`: a replacement or deletion fails the run, and the
  owner deploys it locally.
- No caches on a job that assumes a role (setup-uv `enable-cache: false`, setup-node
  `package-manager-cache: false`): zizmor reports cache poisoning on tag-triggered deploys.
- `set -o pipefail` before piping a command into `tee`, so a failed `cdk diff` fails the step.
- `make package` runs before any synth, diff or deploy (`cdk-synth.md`). The jobs run on `ubuntu-24.04-arm`:
  the artifact and the Lambda image are arm64, so the packaging tests run them without emulation. A job that
  runs the packaging tests sets `PACKAGING_REQUIRE: "1"`.
- A job that assumes a role never starts a container: the tests (DynamoDB Local, WireMock, moto server, the
  Lambda image, Ryuk with the Docker socket) run in a `test` job without `id-token`, which the deploy job
  `needs`.
- Workflows select only `BffSubscriptions*-<env-slug>`; the access stack stays outside that selector.
- actionlint and zizmor run through pre-commit (locally and in CI): fix their findings, never ignore
  one without a one-line reason.
