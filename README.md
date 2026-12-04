# cdk-bff-subscriptions

The web entry of the subscriptions API: the backend half of the web BFF. An HTTP API behind the
Amplify proxy (`/api/*`), `lambda-auth` (OAuth 2.0 authorization code + PKCE with a confidential
Cognito client, sessions in a cookie), the session authorizer that turns the cookie into the user
context, and the routes that map its HTTP paths to Lambda functions.

## Stacks

| Stack                                     | What it owns                                                                                                                                                                        |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `BffSubscriptionsData-<env-slug>`         | `sessions` and `identities` tables, session KMS key, login-state secret, the web Cognito client and its secret                                                                      |
| `BffSubscriptions-<env-slug>`             | HTTP API (without a stage) and the parameters that publish it                                                                                                                       |
| `BffSubscriptionsAuth-<env-slug>`         | the `lambda-auth` functions, the `/auth/*` routes and their throttling, `GET /v1/identities/me`, the `session` authorizer and its parameter, the `origin` authorizer, X-Ray, alarms |
| `BffSubscriptionsStage-<env-slug>`        | the `$default` stage: default and per-route throttling, access logs. Deployed after every stack with routes                                                                         |
| `GithubAccessBffSubscriptions-<env-slug>` | the GitHub Actions deploy and diff roles, deployed locally only                                                                                                                     |

## Modules

The Lambda code is a uv workspace under `modules/`: one hexagon per module, in the `bff_subscriptions`
namespace package. The artifact (`dist/web/package`) ships every module.

| Module                            | What it owns                                                                                                                            |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `web` (`bff_subscriptions.web`)   | the token handler: the `/auth/*` controllers, the cookie session, the Cognito code flow, the session authorizer and the Lambda handlers |
| `auth` (`bff_subscriptions.auth`) | the identity mapping, from the IdP subject to the identity and its derived `personId`, which every entry reuses                         |

A module calls another only through the callee's internal inbound adapter (`adapter/inbound/internal/`),
from an outbound adapter of its own (`adapter/outbound/internal/`). The callee builds that adapter in its
`config/`, and only the caller's Lambda handlers call that builder. import-linter enforces both rules.

## Routes

| Stack                  | Routes                                                                                                  | Authorizer                                                         | Target                               |
| ---------------------- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------ |
| `BffSubscriptionsAuth` | `GET /auth/login`, `GET /auth/callback`, `GET /auth/session`, `POST /auth/refresh`, `POST /auth/logout` | none; `origin` when the platform's origin-verify mode is `enforce` | this repo's `lambda-auth` functions  |
| `BffSubscriptionsAuth` | `GET /v1/identities/me`                                                                                 | `session`                                                          | `lambda-auth`, from the identity row |

The `session` authorizer passes `{identityId, personId?}` in `requestContext.authorizer.lambda`.
Both authorizers first compare the `x-amzn-waf-origin-verify` header with the platform's origin-verify secret:
`off` skips it, `insert` logs a missing or wrong header and lets it through, `enforce` answers 403. Under
`enforce` the header is also an identity source of `session`, so a request without it gets a 401 from API Gateway.

## Registering a route from another repository

Each repository defines its own routes on this HTTP API, from the IDs published in SSM. The route's
Lambda integration creates the invoke permission in that repository's stack, on its own function. The
`$default` stage auto-deploys, so the route goes live without redeploying this repository.

### Path prefixes

Two stacks cannot create the same route key: each prefix has one owner.

| Prefix             | Owner                   | Registered today by    |
| ------------------ | ----------------------- | ---------------------- |
| `/auth/*`          | `cdk-bff-subscriptions` | `BffSubscriptionsAuth` |
| `/v1/identities/*` | `cdk-bff-subscriptions` | `BffSubscriptionsAuth` |
| `/v1/people/*`     | `cdk-modulith-core`     | `cdk-modulith-core`    |

A new prefix is added to this table before its first route is deployed.

### Every route has an authorizer

`infra/web_api_route.py` defines `WebApiRoute`, an `HttpRoute` that refuses to synthesise
without an authorizer unless its route key is in `ANONYMOUS_ROUTE_KEYS`. Each repository keeps its own
copy of the file, with its own anonymous list (empty unless the repository serves public routes), and a
template test asserting the `AuthorizationType` of every `AWS::ApiGatewayV2::Route` it creates. In this
repository the `/auth/*` routes get an `Fn::If` on the `OriginVerifyEnforced` condition: `CUSTOM` with the
`origin` authorizer under `enforce`, `NONE` otherwise.

```python
env_slug = environment_config.env_slug
api_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-bff-subscriptions/web-api/api-id")
session_authorizer_id = StringParameter.value_for_string_parameter(
    self, f"/avila-labs/{env_slug}/cdk-bff-subscriptions/web-api/session-authorizer-id"
)
web_api = HttpApi.from_http_api_attributes(self, "WebApi", http_api_id=api_id)
session_authorizer = HttpAuthorizer.from_http_authorizer_attributes(
    self, "SessionAuthorizer", authorizer_id=session_authorizer_id, authorizer_type="CUSTOM"
)
WebApiRoute(
    self,
    "CreatePersonRoute",
    http_api=web_api,
    route_key=HttpRouteKey.with_("/v1/people", HttpMethod.POST),
    integration=HttpLambdaIntegration("CreatePersonIntegration", create_person_function),
    authorizer=session_authorizer,
)
```

Throttling stays here: the default and per-route limits are settings of the `$default` stage
(`BffSubscriptionsStage`). A route registered elsewhere gets the stage's default limits unless a
`RouteThrottle` for its key is added to this repository.

## Contract (SSM Parameter Store)

### Published

| Parameter                                                                    | Value                                                    | Read by                                         |
| ---------------------------------------------------------------------------- | -------------------------------------------------------- | ----------------------------------------------- |
| `/avila-labs/<env-slug>/cdk-bff-subscriptions/api-url`                       | The HTTP API's `execute-api` endpoint, no trailing slash | `web-subscriptions` (the `/api/<*>` proxy rule) |
| `/avila-labs/<env-slug>/cdk-bff-subscriptions/web-api/api-id`                | The HTTP API's ID                                        | `cdk-modulith-core` (its routes)                |
| `/avila-labs/<env-slug>/cdk-bff-subscriptions/web-api/session-authorizer-id` | The ID of the `session` API Gateway authorizer           | `cdk-modulith-core` (its routes)                |

Secrets Manager: `avila-labs/<env-slug>/cdk-bff-subscriptions/cognito/client-secret` and
`avila-labs/<env-slug>/cdk-bff-subscriptions/login-state-secret`, read only by this repo's own Lambdas. Both
authorizers read the replica of the platform's `avila-labs/<env-slug>/cdk-platform-infra/waf/origin-verify`.

### Read at deploy time

| Parameter                                                                                      | Producer             |
| ---------------------------------------------------------------------------------------------- | -------------------- |
| `/avila-labs/<env-slug>/cdk-platform-infra/cognito/{user-pool-id,domain,issuer-url}`           | `cdk-platform-infra` |
| `/avila-labs/<env-slug>/cdk-platform-infra/waf/{origin-verify-mode,origin-verify-secret-name}` | `cdk-platform-infra` |
| `/avila-labs/<env-slug>/web-subscriptions/chocala-web-subscriptions-<env-slug>/url`            | `web-subscriptions`  |
| `/avila-labs/<env-slug>/web-subscriptions/chocala-web-landing-<env-slug>/url`                  | `web-subscriptions`  |

## Commands

| Command                           | What it does                                                                                                 |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `make install`                    | `uv sync` and the pre-commit hooks                                                                           |
| `make check`                      | pre-commit, mypy, import-linter, complexipy, coverage, synth                                                 |
| `make test-int test-func`         | integration and functional layers (Docker)                                                                   |
| `make test-pkg`                   | builds `dist/web/package` and runs it in the arm64 Lambda image (Docker)                                     |
| `make diff-dev`, `make diff-prod` | `cdk diff` of every stack but the access one                                                                 |
| `make deploy-dev`                 | deploys every stack but the access one to dev; `make deploy-prod` is run by the owner only                   |
| `make deploy-github-stack-dev`    | deploys the GitHub Actions roles; `make deploy-github-stack-prod` too, both run by the owner only            |
| `make migrate-identities-dev`     | dry run of the identities migration; `APPLY=1` writes it; `make migrate-identities-prod` is run by the owner |

## Migrating identities from `cdk-modulith-core`

`scripts/migrate_identities.py` copies the modulith's `identities` rows into this repo's table. It keeps
`identityId` and a stored `personId`, derives the missing `personId`, and never overwrites a row. It is
idempotent. One `cdk deploy` cannot run it between the two stacks, so per environment:

1. Deploy the data stack alone: `make package`, then
   `npx --yes aws-cdk@2 deploy --exclusively 'BffSubscriptionsData-<env-slug>' --profile avila-labs-<dev|prod>`.
2. `make migrate-identities-<dev|prod>`, read the report, then the same with `APPLY=1`.
3. Deploy the rest: merge to `main` for dev, push the tag for prod.
4. Run step 2 again with `APPLY=1`. It copies the identities the modulith created in the meantime, and exits
   with 1 if a subject signed in during the gap and got a second identity (`conflict`).

## Retained resources

`cdk destroy` leaves the web Cognito client behind (`RemovalPolicy.RETAIN`). After destroying
`BffSubscriptionsData-<env-slug>` on purpose, delete it by hand:

```sh
aws cognito-idp delete-user-pool-client --profile avila-labs-<dev|prod> \
  --user-pool-id <user-pool-id> --client-id <client-id>
```

## Deploys

GitHub Actions deploys the `BffSubscriptions*-<env-slug>` stacks; the local `make deploy-*` targets
keep working.

- **Pull request:** the "CDK diff" checks show the development and production diffs in the job
  summary.
- **Merge to `main`:** "Deploy DEV" runs the tests and deploys `BffSubscriptions*-development`.
- **Tag `v*.*.*` pushed by the owner:** "Deploy PROD" runs the tests, shows the diff and deploys
  `BffSubscriptions*-production`. AWS refuses the role to anyone else.
- **Replacements and deletions** fail in CI (`--require-approval destructive`): deploy them locally.

The roles live in `GithubAccessBffSubscriptions-<env-slug>` and are deployed only from a workstation,
before the first workflow run: `make deploy-github-stack-dev` and `make deploy-github-stack-prod`.

### Who can deploy

|        | DEV                                                                 | PROD                               |
| ------ | ------------------------------------------------------------------- | ---------------------------------- |
| Local  | anyone with the dev SSO profile                                     | the owner only                     |
| GitHub | every push to `main`, or _Run workflow_ on _Deploy DEV_ from `main` | a `vX.Y.Z` tag pushed by the owner |
