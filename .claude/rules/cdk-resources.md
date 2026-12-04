---
paths:
  - "infra/stacks/**"
  - "app.py"
---

# CDK resources

- Stacks per environment, named with the slug:

  | Stack                                     | Holds                                                                                                   |
  | ----------------------------------------- | ------------------------------------------------------------------------------------------------------- |
  | `BffSubscriptionsData-<env-slug>`         | the stateful resources: `sessions` and `identities` tables, session key, login-state secret, web client |
  | `BffSubscriptions-<env-slug>`             | the web HTTP API (without a stage) and the parameters that publish it                                   |
  | `BffSubscriptionsAuth-<env-slug>`         | the auth function, session and origin authorizers, `/auth/*` routes, `GET /v1/identities/me`, alarms    |
  | `BffSubscriptionsStage-<env-slug>`        | the `$default` stage, its throttling and access logs; deployed after every stack with routes            |
  | `BffSubscriptionsCloudWatch-<env-slug>`   | the Lambda dashboard                                                                                    |
  | `GithubAccessBffSubscriptions-<env-slug>` | the GitHub Actions OIDC roles                                                                           |

  A failure in a stack without state never touches `BffSubscriptionsData`. `GithubAccessBffSubscriptions`
  stays outside the `BffSubscriptions*` selector so CI never deploys the roles it runs as; the owner deploys
  it locally with `make deploy-github-stack-*`.

- Tables are `TableV2`, on demand, with `RemovalPolicy.RETAIN` and deletion protection in every environment;
  point-in-time recovery on every table except `sessions`, whose rows expire by TTL. The web client and the
  session key keep `RemovalPolicy.RETAIN`.
- Every stack tags itself with `Project` (`cdk-bff-subscriptions`), `Environment` (`environment_config.env`:
  `DEVELOPMENT|PRODUCTION`) and `ManagedBy` (`cdk`), three `Tags.of(self).add(...)` lines.
- IAM statements are on the exact ARNs. A table with indexes gets explicit `PolicyStatement`s: its
  `grant*()` adds `index/*`. The only `*` allowed is X-Ray's (`xray:PutTraceSegments`,
  `xray:PutTelemetryRecords`), which takes no resource.
- `function_name` is `bff-subscriptions-<role>-function-<env-slug>`. Runtime `PYTHON_3_14`, `ARM_64`, JSON
  logs to the function's log group `/avila-labs/<env-slug>/bff-subscriptions-<role>-lambda-log-group`.
