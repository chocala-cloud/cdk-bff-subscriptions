# Modules

This repo's Lambda code is a set of **modules** (`auth`, `web`). Each module is a uv workspace member with
one hexagonal Python package in the `bff_subscriptions` namespace. Unlike cdk-modulith-core's, they ship in
one artifact (`dist/web/package`) and run in the same functions, so one module may call another in-process.

## Boundaries

- A module calls another only through the callee's internal inbound adapter (`adapter/inbound/internal/`),
  from an outbound adapter of its own (`adapter/outbound/internal/`) that implements a port of the caller's
  domain. The callee builds that adapter in its `config/`, and only the caller's Lambda handlers call that
  builder.
- `auth` never depends on `web`, and `web`'s domain knows nothing of `auth`. import-linter enforces it
  (`Auth never depends on web`, `Web reaches auth only through its internal client and its config`,
  `Web domain knows nothing of auth`, `Only the web lambdas wire auth`); a new module adds its contracts there.
- A Lambda never invokes another Lambda to build a response.

## What this repo exposes

- The web HTTP API and its session authorizer, by the IDs it publishes in SSM (`ssm-contract.md`). Other repos
  register their own routes with their copy of `WebApiRoute` (`infra/web_api_route.py`), which refuses a route
  without an authorizer unless its route key is in `ANONYMOUS_ROUTE_KEYS`. Each path prefix has one owner
  (README § Path prefixes); a new prefix goes in that table before its first route is deployed.
- **Data rule:** the session authorizer puts the facts about the user (`identityId`, `personId`) in
  `requestContext.authorizer.lambda`; a route reads them only from there, and the body carries only what the
  user provides. A `personId` that is missing, `null` or empty means "no person".

## Adding a module

1. `modules/<m>/pyproject.toml` (`name = "bff-subscriptions-<m>"`, `module-name = "bff_subscriptions.<m>"`)
   and `src/bff_subscriptions/<m>/` with `py.typed` and the hexagonal packages; never a
   `bff_subscriptions/__init__.py`.
2. Root `pyproject.toml`: the dependency and `[tool.uv.sources]`. When web's functions import it, it is also a
   dependency of `modules/web/pyproject.toml`: `scripts/build_artifact.sh` exports web's dependencies.
3. `mypy.ini` `mypy_path`, `ruff.toml` `src`, `.coveragerc.toml` `source`.
4. `.importlinter`: its contracts with the modules it calls or is called by.
5. Tests (`testing-strategy.md`): unit and integration under `tests/<layer>/<m>/`; its business cases in
   `tests/functional/test_<case>.py`; its tables in `tests/support/containers.py`; its Lambdas' cached builders
   in the wiring fixture of `tests/functional/conftest.py`; the packaging test checks it ships.
