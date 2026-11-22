---
paths:
  - "tests/**"
---

# Testing conventions

The invariants every test in this repo keeps. Tests for a production change are written after the owner
approves its `cdk diff` (`workflow.md`).

## Layers

| Layer       | Directory / marker                  | What it tests                                                                                                                                                                                       | Doubles                                                                                    |
| ----------- | ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| unit        | `tests/unit` / `unit`               | use cases, services (`domain/service/`), models, config, pure helpers (`common/util/`, URL and cookie builders); **never a handler or an internal adapter, never Docker**                           | hand-written `Protocol` stubs from `tests/support/<module>/stubs.py`                       |
| integration | `tests/integration` / `integration` | **one** adapter at its boundary: an inbound handler fed the AWS event with its use case stubbed, an internal adapter with the callee's ports stubbed, or an outbound adapter against its technology | inbound and internal: stubs, no container; outbound: DynamoDB Local, WireMock, moto server |
| functional  | `tests/functional` / `functional`   | end-to-end **business cases**, across modules when the case crosses them: the real environment → real adapters → handlers                                                                           | the same containers; nothing of the app is stubbed                                         |
| packaging   | `tests/packaging` / `packaging`     | `dist/web/package`: every module under the namespace package, no build dependencies, no AWS SDK, unchecked-hash bytecode, arm64, sizes, the Lambda runtime (RIE)                                    | Docker; `PACKAGING_REQUIRE=1` turns a skip into a failure                                  |
| infra       | `tests/infra` / `infra`             | the synthesised templates and the validation in `infra/config/`                                                                                                                                     | none: synth is pure                                                                        |
| mutation    | `make mutation`                     | that the infra tests notice changes; mutmut 3 cannot map `modules/<m>/src`, so the modules are not mutated                                                                                          | mutmut (`--max-children 1` for CDK code)                                                   |

import-linter keeps the layers independent of each other, and `tests.unit` free of I/O libraries, of
`bff_subscriptions.*.lambdas`, of `bff_subscriptions.*.adapter.inbound` and of Powertools.

## Naming and structure

- A unit or integration test module mirrors its module: `tests/<layer>/<module>/<path>/test_<file>.py` for
  `modules/<module>/src/bff_subscriptions/<module>/<path>/<file>.py` (an inbound integration test mirrors
  its controller, even though it calls the Lambda's `handler`); `tests/infra/<path>/test_<file>.py` for
  `infra/`. Each declares `pytestmark = pytest.mark.<layer>`.
- A functional test module is named after its business case: `tests/functional/test_<case>.py`. Each case is
  one multi-step test: generated values (cookies, the state, the session) flow from one step to the next.
- Tests of `tests/support/` live in the layer that can run them: `tests/unit/support/` (pure helpers) and
  `tests/integration/support/` (the container lifecycle).
- Test name: `test_<subject>_<behaviour>` in plain English. Never `test_should_*`, never a number, never a
  layer suffix: the marker says the layer.
- One behaviour per test, arrange / act / assert separated by a blank line.
- Tests are independent of order: pytest-randomly shuffles them on every run.
- `@pytest.mark.parametrize` gets `ids=` when the values do not explain the case.

## Containers and test data

- **One file configures every container:** `tests/support/containers.py` (images with a pinned tag, ports,
  readiness, emulator credentials, the tables created from the synthesised data stack, how data is loaded and
  reset). Nothing else starts a container.

  | Container      | Stands in for                                      |
  | -------------- | -------------------------------------------------- |
  | DynamoDB Local | the `sessions` and `identities` tables             |
  | WireMock       | Cognito's token endpoint and JWKS, Secrets Manager |
  | moto server    | KMS: encrypt and decrypt round-trip                |

- **WireMock listens on a fixed host port**, so the ID tokens and the JWKS in `fixtures/wiremock/cognito/` can
  carry its issuer URL. `uv run python -m tests.support.cognito` signs them, with a key it generates and
  discards, and expiring far in the future; re-running it re-signs every token and the JWKS together. No private
  key is kept. WireMock also listens on HTTPS (`WireMock.https_host`, a self-signed certificate) so a test reaches
  `https://{domain}/oauth2/token`, the path production takes without `COGNITO_ENDPOINT_URL`.
- **`tests/conftest.py` runs their lifecycle.** It is the only place with `scope="session"` fixtures:
  imported into two conftest files, each layer would start its own container. A container starts the first
  time a test of the run needs it and stops when the run ends; a test that uses none (unit, inbound) starts
  none.
- **A test declares its data with markers**, files relative to `tests/<layer>/fixtures/`:
  `@pytest.mark.dynamodb_items("<table>", "<file>.json", ...)` (`fixtures/dynamodb/<table>/`) and
  `@pytest.mark.wiremock_stubs("<file>.json", ...)` (`fixtures/wiremock/`, WireMock's own mapping format).
  Markers on the module (`pytestmark`) and on the test add up.
- **Every test that uses a container runs the same phases, in order:**

  | Phase              | What happens                                                                  | Who                     |
  | ------------------ | ----------------------------------------------------------------------------- | ----------------------- |
  | 1. Reset           | every table emptied (the tables stay); WireMock's mappings and requests reset | `tests/conftest.py`     |
  |                    | moto server reset (its keys are gone)                                         |                         |
  | 2. Load            | the files of `dynamodb_items` / `wiremock_stubs`; a session key in moto       | `tests/conftest.py`     |
  | 3. Test setup      | environment variables, a stubbed `_build_<use_case>_port`                     | the test's own fixtures |
  | 4. Run             | arrange / act / assert                                                        | the test                |
  | When the test ends | nothing: the data stays until the next reset, to inspect a failure            | —                       |

  Only phase 1 deletes and only phase 2 loads fixtures. A fixture that touches a container depends on
  `dynamodb`, `wiremock` or `kms`, never on the session fixtures, so pytest cannot run it before phases 1–2.

- DynamoDB items are plain JSON as the app stores them (numbers read as `Decimal`), not DynamoDB's typed JSON.
- What WireMock received is asserted with `WireMock.count_requests` (a fresh session never calls Cognito).

## Inputs and expected values

- **Never build an incoming event in Python**: load `tests/<layer>/fixtures/events/*.json`. A test may only
  replace `body` with a body from a cases file (`<route>_*_bodies.json`) or fill in a value generated
  earlier in the same test (a cookie, the state, an identity ID). A test of a request helper
  (`common/util/adapter/http/`) may set the one header or cookie it parses. `tests/integration/test_event_fixtures.py`
  validates every event fixture against its model (`http_api_v2`, `api_gateway_authorizer_v2`).
- **Outputs are compared against JSON** in `tests/<layer>/fixtures/responses/`; an HTTP response is compared
  with its `body` parsed (`to_json_response`). Integration compares by equality. Functional uses
  `assert_matches`, where the placeholders of `tests/support/expected.py` stand for what the app generates
  (`<ulid>`, `<timestamp>`, `<token>` for a state, a challenge or a cookie value, `<seconds>` for a `Max-Age`
  that follows the clock), and nothing else. A placeholder may stand inside a string (a cookie, a URL).
- What an outbound adapter returns, and what a stubbed use case received, is asserted in Python with the domain
  objects of `tests/support/factory/`.
- Config objects come from the factories in `tests/support/factory/` (`create_config`), keyword-only, with
  `TEST_*` defaults. A rejection test passes the bad value to the factory.
- Expected outputs are written **literally** (an SSM path, an IAM statement, a response body, a cookie), so the
  test pins the contract instead of recomputing it.
- Clocks and ID generators are injected: tests pass fixed values.

## Doubles

- Unit tests use hand-written stubs that subclass the port and record what they received.
  `unittest.mock` only to assert that something was **not** called.
- An inbound integration test calls the Lambda's `handler` with the builder of its use case's port replaced by
  `monkeypatch.setattr(<lambda module>, "_build_<use_case>_port", lambda: stub)`.
- **Never mock a boto3 or an HTTP client** to assert what it sends: DynamoDB rejects what a mock accepts.
  Stateless calls go to the real client against WireMock; stateful ones to DynamoDB Local or moto server.
  No respx, pytest-httpserver or moto's in-process `mock_aws`.
- **The test tables come from the synthesised templates** (`tests/support/containers.py`): one source of truth
  for keys and indexes. The exception is `modulith_identities`, cdk-modulith-core's table that
  `scripts/migrate_identities.py` reads: this repo cannot synthesise it.
- `monkeypatch.setenv` only in `tests/functional`, where `os.environ` is the seam: `AWS_ENDPOINT_URL_<SERVICE>`
  points boto3 at the containers and `COGNITO_ENDPOINT_URL` the Cognito client at WireMock. A fixture clears each
  Lambda's cached builders (`_build_<use_case>_port`, the shared DynamoDB resource and secrets provider) and
  closes the HTTP clients they opened, around every test.
- Functional runs on the real clock: a case makes time pass by moving the stored session's timestamps back, as a
  named step (`_let_two_hours_pass`).

## Infra tests

- Build apps with `tests.support.cdk_app.create_app()` (feature flags from `cdk.json`), never a bare `App()`.
- The synthesised `Template` is a function-scoped fixture; never `scope="module"` (mutmut maps mutants to the
  tests that build the stack).
- Each stack module has `test_logical_ids_never_change` with the exact set of logical IDs.
- A published contract (the SSM parameters a stack writes) is asserted by exact equality; the parameters it
  reads, by the exact set of their defaults.
- Every cloud-only property is asserted: IAM actions and resources (no `*` except X-Ray's), `DeletionPolicy`/
  `UpdateReplacePolicy`, deletion protection, point-in-time recovery, TTL, key rotation, the app client's
  callback and logout URLs, the authorizer's identity sources and cache, route throttles.
- `resource_count_is` pins the count of each resource type a stack owns.
- Every `handler=` string resolves with `importlib` + `getattr`.

## Assertions

- Plain `assert`; structured template matchers (`has_resource_properties`, `find_resources`,
  `resource_count_is`, `Match.object_like`); no substring checks on `to_json()`.
- Never wrap `has_resource_properties` in `Match.not_`. Every negative or enumerating assertion carries a
  guard proving its subject was found (`assert policies, "no policy on the role"`).
- `pytest.raises` always has `match=`.
- `xfail` only with `strict=True` and a `reason`. Never `skip` to make a build pass (packaging skips only when
  Docker or the artifact is missing, and fails under `PACKAGING_REQUIRE=1`).

## Not covered locally

Verified after `make deploy-dev`, never claimed by a local test: IAM enforcement; Cognito's managed login
pages and its real token endpoint; the authorizer's cache and the route throttles on API Gateway; the routes
other repos register on the web API.

## Red tests, coverage and mutation

- A red test means the expectation is suspect first: re-derive it from the real output. Never relax an
  assertion, widen a matcher or skip to turn it green.
- A production change repairs the tests it breaks; a deleted resource deletes its assertions.
- Coverage stays at or above `fail_under` (a ratchet: raise it, never lower it).
- Surviving mutants on changed lines are killed with a test or justified in the PR.
