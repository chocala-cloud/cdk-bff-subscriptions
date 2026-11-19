# cdk-bff-subscriptions

The web entry of the subscriptions API: the backend half of the web BFF. An HTTP API behind the
Amplify proxy (`/api/*`), `lambda-auth` (OAuth 2.0 authorization code + PKCE with a confidential
Cognito client, sessions in a cookie), the session authorizer that turns the cookie into the user
context, and one routes stack per area that maps its HTTP routes to Lambda functions.

## Stacks

| Stack                                     | What it owns                                                                                                 |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `BffSubscriptionsData-<env-slug>`         | `sessions` table, session KMS key, login-state secret, the web Cognito client and its secret                 |
| `BffSubscriptions-<env-slug>`             | HTTP API (without a stage), the `lambda-auth` functions, the session authorizer, X-Ray, alarms               |
| `BffSubscriptions<Area>Routes-<env-slug>` | the routes of one area and their throttling: `Auth` today, one per `cdk-modulith-core` module as they arrive |
| `BffSubscriptionsStage-<env-slug>`        | the `$default` stage: default and per-route throttling, access logs. Deployed after every routes stack       |
| `GithubAccessBffSubscriptions-<env-slug>` | the GitHub Actions deploy and diff roles, deployed locally only                                              |

## Routes

| Stack                            | Routes                                                                                                  | Authorizer | Target                                     |
| -------------------------------- | ------------------------------------------------------------------------------------------------------- | ---------- | ------------------------------------------ |
| `BffSubscriptionsAuthRoutes`     | `GET /auth/login`, `GET /auth/callback`, `GET /auth/session`, `POST /auth/refresh`, `POST /auth/logout` | none       | this repo's `lambda-auth` functions        |
| `BffSubscriptionsIdentityRoutes` | `GET /v1/identities/me`                                                                                 | `session`  | `cdk-modulith-core` identity `GetIdentity` |
| `BffSubscriptionsPersonRoutes`   | `POST /v1/people`                                                                                       | `session`  | `cdk-modulith-core` person `CreatePerson`  |

The `session` authorizer passes `{identityId, personId?}` in `requestContext.authorizer.lambda`.

## Contract (SSM Parameter Store)

### Published

| Parameter                                              | Value                                                    | Read by                                         |
| ------------------------------------------------------ | -------------------------------------------------------- | ----------------------------------------------- |
| `/avila-labs/<env-slug>/cdk-bff-subscriptions/api-url` | The HTTP API's `execute-api` endpoint, no trailing slash | `web-subscriptions` (the `/api/<*>` proxy rule) |

Secrets Manager: `avila-labs/<env-slug>/cdk-bff-subscriptions/cognito/client-secret` and
`avila-labs/<env-slug>/cdk-bff-subscriptions/login-state-secret`, read only by this repo's own Lambdas.

### Read at deploy time

| Parameter                                                                                                                         | Producer                                |
| --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| `/avila-labs/<env-slug>/cdk-platform-infra/cognito/{user-pool-id,domain,issuer-url}`                                              | `cdk-platform-infra`                    |
| `/avila-labs/<env-slug>/web-subscriptions/chocala-web-subscriptions-<env-slug>/url`                                               | `web-subscriptions`                     |
| `/avila-labs/<env-slug>/web-subscriptions/chocala-web-landing-<env-slug>/url`                                                     | `web-subscriptions`                     |
| `/avila-labs/<env-slug>/cdk-modulith-core/identity/{identities-table-arn,create-identity-function-arn,get-identity-function-arn}` | `cdk-modulith-core` (module `identity`) |
| `/avila-labs/<env-slug>/cdk-modulith-core/person/create-person-function-arn`                                                      | `cdk-modulith-core` (module `person`)   |

## Commands

| Command                              | What it does                                                                                                |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| `make install`                       | `uv sync` and the pre-commit hooks                                                                          |
| `make check`                         | pre-commit, mypy, import-linter, complexipy, coverage, synth                                                |
| `make test-int test-func`            | integration and functional layers (Docker)                                                                  |
| `make test-pkg`                      | builds `dist/package` and runs it in the arm64 Lambda image (Docker)                                        |
| `make diff-dev`, `make diff-prod`    | `cdk diff` of every stack but the access one                                                                |
| `make deploy-dev`                    | deploys every stack but the access one to dev; `make deploy-prod` is run by the owner only                  |
| `make diff-routes-dev ROUTES=Auth`   | `cdk diff` of one routes stack and the stage                                                                |
| `make deploy-routes-dev ROUTES=Auth` | deploys only that routes stack and the stage (`--exclusively`); the `-prod` twins are run by the owner only |
| `make deploy-github-stack-dev`       | deploys the GitHub Actions roles; `make deploy-github-stack-prod` too, both run by the owner only           |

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
