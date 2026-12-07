# cdk-bff-subscriptions

[![CI](https://github.com/chocala-cloud/cdk-bff-subscriptions/actions/workflows/ci.yml/badge.svg)](https://github.com/chocala-cloud/cdk-bff-subscriptions/actions/workflows/ci.yml)

The web's entry to [Chocala](https://github.com/chocala-cloud/ai-product-engineering-context)'s API: an
HTTP API reached through the web app's `/api/*` proxy, the `auth` function that signs people in and keeps
their session on the server, and the session authorizer in front of every `/v1/*` route. Written with the
AWS CDK in Python.

## Why it exists

Chocala is a SaaS where the members of an organization recognise each other with kudos. Its web app
signs people in through Amazon Cognito, but the browser never holds a token: it holds one cookie, and
this repository keeps everything else. It is the backend half of the web's BFF (backend for frontend).

- **The browser holds only a cookie.** The `auth` function completes Cognito's authorization-code flow
  with PKCE as a confidential client, stores the session in DynamoDB and sets the `__Host-avl-session`
  cookie
  ([ADR-003](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/decisions/ADR-003-authenticate-with-cognito-managed-login.md)).
- **The API is reached only through the web app's proxy**, on its default `execute-api` URL, with no
  CloudFront and no custom domain
  ([ADR-007](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/decisions/ADR-007-api-entries-cloudfront-waf-http-apis.md)).
- **The identity mapping lives here**, from the sign-in's subject to the identity and its derived
  `personId`, as a library a future mobile entry reuses
  ([ADR-017](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/decisions/ADR-017-function-granularity-and-cross-boundary-communication.md)
  decisions 6b and 6j).
- **Other repositories register their own routes** on this API, so it never depends on them (ADR-017
  decision 6e).

## Architecture

[![cdk-bff-subscriptions: its six stacks, the request path through the HTTP API, and the repositories around it](.github/readme/architecture.drawio.svg)](.github/readme/architecture.drawio.svg)

The diagram shows what `main` deploys, read on 2026-12-06. Development and production are identical,
each in its own account.

- **`BffSubscriptions`** holds the HTTP API and publishes its URL and ID.
- **`BffSubscriptionsAuth`** holds the three functions, on Python 3.14, arm64 and with X-Ray: `auth`,
  behind the five `/auth/*` routes and `GET /v1/identities/me`; the session authorizer, which turns
  the cookie into the user context and revalidates with Cognito once an hour; and the origin authorizer,
  which guards the `/auth/*` routes once the platform enforces the origin check (see [Security](#security)).
  Three alarms (API 5xx, function errors, throttles) publish to an SNS topic that has no subscriber yet.
- **`BffSubscriptionsData`** holds the stateful resources, all retained: the `sessions` table with a TTL,
  the `identities` table, the KMS key that encrypts refresh tokens, the client and login-state secrets,
  and the web's confidential Cognito app client.
- **`BffSubscriptionsStage`** holds the `$default` stage, deployed after every stack with routes: access
  logs, 100 requests per second (burst 200) by default and 20 (burst 40) on each `/auth/*` route.
- **`BffSubscriptionsCloudWatch`** draws a dashboard of the three functions;
  **`GithubAccessBffSubscriptions`** holds the roles GitHub Actions assumes through OIDC.

The code is a uv workspace under [`modules/`](modules), in the `bff_subscriptions` namespace: `web` is the
token handler (the `/auth/*` controllers, the cookie session, the Cognito flow, both authorizers) and
`auth` is the identity mapping. Each is hexagonal, and `web` reaches `auth` only through its internal
client; [`.importlinter`](.importlinter) enforces both. The sign-in journey is told step by step in the
context repository's
[`flows/sign-in.md`](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/flows/sign-in.md),
the internals in
[`ARCHITECTURE.md`](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/repos/cdk-bff-subscriptions/ARCHITECTURE.md),
and the whole system in its
[AWS architecture](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/infrastructure/aws-architecture.md).

## Costs

Measured in AWS Cost Explorer for November 2026, in US dollars, per environment:

| Service and resource                                        | Development | Production |
| ----------------------------------------------------------- | ----------: | ---------: |
| KMS: the session key                                        |        1.00 |       0.74 |
| Secrets Manager: the client and login-state secrets         |        0.65 |       0.55 |
| API Gateway, Lambda, DynamoDB, SNS, X-Ray and the dashboard |       <0.01 |      <0.01 |
| **This repository**                                         |    **1.65** |   **1.29** |
| The whole account, every repository and tax included        |        4.56 |       4.49 |

The split is by service, because the `Project` tag on every stack is not yet a cost allocation tag, so
Cost Explorer cannot group by repository. Every figure but the last row is before tax. The three
alarms are part of the account's shared CloudWatch cost.

## Getting started

Prerequisites: [mise](https://mise.jdx.dev), which installs the versions pinned in
[`mise.toml`](mise.toml) (Python 3.14, uv, and Node 22 for the CDK CLI), and Docker or Podman: the
integration and functional tests start DynamoDB Local and WireMock with testcontainers, and the packaging
test runs the artifact in the arm64 Lambda image.

```bash
mise install
make install    # uv sync and the pre-commit hooks
make check      # format, types, import contracts, complexity, tests with coverage, synth
```

Run `make install` from the main checkout rather than a worktree: the pre-commit hook is shared by every
worktree. `make check` needs no AWS access. In development, the Cognito client also accepts a web running
on `localhost`, so the web repository can sign in against the development account.

Commands verified on 2026-12-06.

## Deploy

GitHub Actions deploys the `BffSubscriptions*` stacks:

| When                               | Workflow                                         | What it does                                                                       |
| ---------------------------------- | ------------------------------------------------ | ---------------------------------------------------------------------------------- |
| A pull request                     | [CI](.github/workflows/ci.yml)                   | The checks, every test layer and the packaged artifact                             |
| A pull request                     | [CDK diff](.github/workflows/cdk-diff.yml)       | The development and production diffs, in the job summary                           |
| A merge to `main`                  | [Deploy DEV](.github/workflows/deploy-dev.yml)   | Tests, then deploys `BffSubscriptions*-development`                                |
| A `v*.*.*` tag pushed by the owner | [Deploy PROD](.github/workflows/deploy-prod.yml) | Tests, the owner's approval, the diff, then deploys `BffSubscriptions*-production` |

|        | Development                                                         | Production                                                   |
| ------ | ------------------------------------------------------------------- | ------------------------------------------------------------ |
| Local  | anyone with the development SSO profile                             | the owner only                                               |
| GitHub | every push to `main`, or _Run workflow_ on _Deploy DEV_ from `main` | a `vX.Y.Z` tag pushed by the owner, approved in `production` |

- **Credentials.** The workflows assume the roles in `GithubAccessBffSubscriptions-<env-slug>` through
  GitHub OIDC; no AWS key is stored anywhere. The production deploy waits for the owner's approval in the
  GitHub environment `production`, and its role trusts only the owner's runs in that environment. People
  use the AWS SSO profiles `avila-labs-dev` and `avila-labs-prod` with `make diff-dev`, `make deploy-dev`
  and their production twins.
- **Destructive changes** (a replacement or a deletion) fail in CI on purpose
  (`--require-approval destructive`) and are deployed from a workstation.
- **The access stacks** are deployed only from a workstation: `make deploy-github-stack-dev` and
  `make deploy-github-stack-prod`.
- **Retained resources.** Destroying `BffSubscriptionsData` on purpose leaves the tables, the key and the
  Cognito app client behind; the app client is then deleted by hand with
  `aws cognito-idp delete-user-pool-client`.

## Usage

The anonymous routes answer through the web app's proxy:

```bash
curl -i https://app.chocala.cloud/api/auth/session    # 401 without a session cookie, 200 with one
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' https://app.chocala.cloud/api/auth/login
                                                       # 302 to Cognito's managed login
```

The routes are defined in
[`infra/stacks/bff_subscriptions_auth_stack.py`](infra/stacks/bff_subscriptions_auth_stack.py): the five
`/auth/*` routes without an authorizer (the origin authorizer once the platform enforces the origin
check), and `GET /v1/identities/me` behind the session authorizer, which passes `{identityId, personId}`
to the function in `requestContext.authorizer.lambda`.

### Registering a route from another repository

Another repository adds its own routes to this API from two parameters this repository publishes in SSM
Parameter Store, `web-api/api-id` and `web-api/session-authorizer-id`, under
`/avila-labs/<env-slug>/cdk-bff-subscriptions/`. Its Lambda integration creates the invoke permission in
its own stack, and the `$default` stage auto-deploys, so the route goes live without redeploying this
repository. The person module does it in
[`cdk-modulith-core`'s person stack](https://github.com/chocala-cloud/cdk-modulith-core/blob/main/infra/stacks/person_stack.py).

Two rules keep that safe:

- **Each path prefix has one owner**, because two stacks cannot create the same route key. A new prefix
  is added here before its first route is deployed.

  | Prefix             | Owner                   |
  | ------------------ | ----------------------- |
  | `/auth/*`          | `cdk-bff-subscriptions` |
  | `/v1/identities/*` | `cdk-bff-subscriptions` |
  | `/v1/people/*`     | `cdk-modulith-core`     |

- **Every route has an authorizer.** [`infra/web_api_route.py`](infra/web_api_route.py) defines
  `WebApiRoute`, which refuses to synthesise without an authorizer unless the route key is on its
  anonymous list. Each repository keeps its own copy, with a template test on every route's
  `AuthorizationType`. Here the `/auth/*` routes take an `Fn::If` on the `OriginVerifyEnforced`
  condition: `CUSTOM` with the origin authorizer under `enforce`, `NONE` otherwise.

Throttling stays here, as settings of the stage: a route registered elsewhere gets the default limits
unless a per-route limit for its key is added to this repository. The parameters this repository reads
come from [`cdk-platform-infra`](https://github.com/chocala-cloud/cdk-platform-infra) (Cognito, and the
WAF's origin-verify mode and secret name) and
[`web-subscriptions`](https://github.com/chocala-cloud/web-subscriptions) (the apps' URLs, for the
callback and logout URLs); `web-subscriptions` reads its `api-url` back for the proxy.

## Tests

```bash
make test         # every layer
make coverage     # unit, infra and integration, with the 90% coverage floor
make test-func    # the handlers end to end
make test-pkg     # builds dist/web/package and runs it in the arm64 Lambda image
make mutation     # mutation testing, slow
```

| Layer                                     | Proves                                                                    |
| ----------------------------------------- | ------------------------------------------------------------------------- |
| [`tests/unit/`](tests/unit)               | The use cases, the domain services and the configuration, with no I/O     |
| [`tests/integration/`](tests/integration) | Each adapter against DynamoDB Local and a WireMock Cognito                |
| [`tests/functional/`](tests/functional)   | Each handler, from an API Gateway event to its response and cookies       |
| [`tests/packaging/`](tests/packaging)     | The built artifact runs in the Lambda image                               |
| [`tests/infra/`](tests/infra)             | Each stack's template: routes, authorizers, throttles, retained resources |

The import contracts in [`.importlinter`](.importlinter) also keep the layers independent and the unit
tests free of I/O. A new route comes with its use case's unit tests, a functional fixture and the
template assertion on its authorizer.

## Security

- **The cookie** is `__Host-` prefixed, `Secure`, `HttpOnly` and `SameSite=Lax`; it carries only a
  session ID.
- **Tokens stay on the server.** Refresh tokens are encrypted with the KMS key; the Cognito client secret
  and the login-state secret live in Secrets Manager and are read only by this repository's functions.
- **Only through the proxy.** The platform's WAF, in front of the web app, adds an `x-amzn-waf-origin-verify`
  header to what the proxy forwards. Both authorizers compare it with the current and previous values of
  the platform's origin-verify secret, replicated to this account, and the platform's mode decides the
  outcome: `off` skips the check, `insert` logs a missing or wrong header and lets the request through,
  `enforce` answers 403. Under `enforce` the header is also an identity source, so a request without it gets
  a 401 from API Gateway before any function runs.
- **Abuse limits.** Each `/auth/*` route is throttled on its own, and the alarms watch errors and
  throttles.
- **No long-lived credentials.** CI uses GitHub OIDC roles; people use AWS SSO.
- **Reporting a vulnerability:** use this repository's Security tab, _Report a vulnerability_, rather
  than a public issue.

## Contributing

Contributions are by invitation, and issues are welcome. Branches, commits and pull requests follow the
conventions in the context repository's
[`CONTRIBUTING.md`](https://github.com/chocala-cloud/ai-product-engineering-context/blob/main/CONTRIBUTING.md).
`.orca/new-worktree.sh` creates a worktree for a new branch with that naming.

## Status

Deployed in both environments. The organization authorizer is agreed and not built yet; the origin check
blocks nothing until the platform's mode is `enforce`; the SNS topic gets a subscriber with the alarms'
owner. Work in progress is tracked in this repository's
[issues](https://github.com/chocala-cloud/cdk-bff-subscriptions/issues).

## Licence

© 2026 Anderson Gonzalez. All rights reserved.
