---
paths:
  - "tests/**"
  - "pyproject.toml"
  - "docs/**/*.md"
---

# Testing conventions

This file holds the **invariants**: what must be true of any test in this repo. The **procedure**
(when to write them, templates, run protocol, mutation testing) lives in the
[`generate-infra-tests`](../skills/generate-infra-tests/SKILL.md) skill. Don't restate one in the
other.

The system under test is the synthesised template, plus the validation in `infra/config/`. There is
one layer: `tests/infra/`, mirroring `infra/`.

## Naming and structure

- Test module: `tests/infra/<path>/test_<module>.py`, mirroring the module under test. Each declares
  `pytestmark = pytest.mark.infra`.
- Test name: `test_<subject>_<behaviour>` in plain English (`test_zone_is_imported_not_created`).
  Never `test_should_*`, never a number.
- The synthesised `Template` is a function-scoped fixture (the default, no `scope=`). A variant
  config gets its own fixture. Never `scope="module"`: mutmut maps mutants to the tests that build
  the stack, so a test reusing a module fixture is never run against a mutant.
- One behaviour per test, in arrange / act / assert order, the phases separated by a blank line.
  `# arrange`, `# act`, `# assert` comments are welcome when they help to read the test; a two-line
  test needs none.
- Tests are independent of order: pytest-randomly shuffles them on every run.
- `@pytest.mark.parametrize` gets `ids=` when the values do not explain the case on their own.

## Factories and apps

- Build config objects with the factory functions of `tests/support/factory/config.py`
  (`create_delegation`, `create_zone`, `create_waf`, `create_config`): one per config type, keyword-only overrides,
  defaults from `TEST_*` constants. Never call `Delegation(...)`, `ZoneConfig(...)` or
  `WafConfig(...)` or `EnvironmentConfig(...)` in a test; a rejection test passes the bad value to the factory.
- A variation of an object already built is `dataclasses.replace(obj, field=value)`. A field the tests
  vary repeatedly becomes a factory parameter instead.
- A new config type gets its factory in the same change. A new config field gets a factory parameter
  only when a test varies it.
- Inputs come from the `TEST_*` constants. **Expected outputs are written literally** (an SSM path, a
  `DomainName`), so the test pins the contract instead of recomputing it.
- Only `test_environments.py` and `test_app.py` use the real `environments`.
- Build apps with `tests.support.cdk_app.create_app()` (feature flags from `cdk.json`). Never a bare
  `App()` in stack tests: the tested template would differ from the deployed one. (`app.py`'s
  `build_app()` uses a bare `App()` on purpose: the CLI injects `cdk.json`'s context when it runs it.)

## What to assert

- Every infra change ships with an assertion in `tests/infra/`.
- Each stack module has a `test_logical_ids_never_change` asserting the exact set of logical IDs: a
  renamed construct ID replaces the resource. A deliberate new resource adds its ID there.
- Every property that only exists in the cloud is asserted on the template: IAM actions and resource
  ARNs (no `*`), `DeletionPolicy`/`UpdateReplacePolicy` and deletion protection on stateful
  resources, WAF scope, rules and default action.
- A published contract (the set of SSM parameter names) is asserted by exact equality, not
  membership, so an extra or a missing parameter fails.
- The count of each resource type the stack owns is pinned with `resource_count_is`.

## Assertions

- Plain `assert`, which pytest rewrites to show every value on failure. No `unittest` assertion
  methods, no assertion libraries.
- No `unittest.mock`, `monkeypatch` or patched AWS clients: synth is pure, so there is nothing to
  double. A test that seems to need one is testing the wrong thing.
- Structured matchers only (`has_resource_properties`, `find_resources`, `resource_count_is`,
  `Match.object_like`). No substring checks on `to_json()`.
- `has_resource_properties` passes when **any one** resource matches. Never wrap it in `Match.not_`;
  for "none has P" use `resource_count_is(type, 0)` or enumerate `find_resources`. For "every X has P",
  enumerate `find_resources` too.
- Every negative or enumerating assertion carries a guard proving its subject was found
  (`assert policies, "no policy on the role"`). Without it, a renamed construct makes the test pass
  vacuously.
- `pytest.raises` always has `match=` on the message.
- `xfail` only with `strict=True` and a `reason`. Never `skip` a test to make a build pass.

## Anti-patterns a reviewer checks

- A config type constructed in a test instead of through its factory.
- A test that depends on another test having run first.
- A bare `App()` in a stack test.
- `Match.not_` around `has_resource_properties`, or a negative assertion without a guard.
- A test that cannot fail (`assert True`, an assertion over an empty collection, a `parametrize` over
  a list that can be empty).
- **Incomplete coverage of the change:** every resource or property the change adds has an assertion,
  and every validation it adds has a rejection test. A survivor in mutation testing on a changed line
  is the proof (`design/boy-scout.md`).

## Not covered by synth tests

Never claim these are tested by `tests/infra/`. They are verified after `make deploy-dev`:

| Behaviour                                   | Why synth cannot answer               |
| ------------------------------------------- | ------------------------------------- |
| IAM enforcement                             | no local emulator enforces IAM        |
| Certificate DNS validation completes        | ACM validates against live DNS        |
| NS delegation resolves                      | needs public DNS                      |
| WAF blocks or allows a request              | evaluated at the edge                 |
| Cognito custom domain and hosted UI respond | depends on certificate and CloudFront |

## A red test means the expectation is suspect first

Re-derive the expected value from the synthesised template (`cdk.out/` or `template.to_json()` in a
debugger) before concluding the stack is wrong. **Never relax an assertion, widen a matcher or
`skip` to make a red test green.**

## A production change repairs the tests it breaks

Adjusting tests broken by a signature or construct change is collateral: fix the call, don't invent
new scenarios in the same pass. A deleted resource deletes its assertions; a moved one moves them.

## Coverage

Coverage on `infra/` stays at or above `fail_under` in `pyproject.toml`. It is a ratchet: raise it
when the real figure rises, never lower it to make a build pass.
