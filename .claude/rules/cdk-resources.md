---
paths:
  - "infra/stacks/**"
  - "app.py"
---

# CDK resources

- Stateful resources (User Pool) keep `RemovalPolicy.RETAIN` and deletion protection in every environment.
- CloudFront-scope resources (certificates for CloudFront or Cognito custom domains, `CLOUDFRONT` web ACLs) go only in `PlatformGlobalStack` (us-east-1).
- Every stack tags itself with `Project`, `Environment` (`environment_config.env`: `DEVELOPMENT|PRODUCTION`) and `ManagedBy` (three `Tags.of(self).add(...)` lines).
- Stack names use the slug: `BffSubscriptionsData-<env-slug>` (stateful: sessions table, keys, secrets, web client), `BffSubscriptions-<env-slug>` (WebApi: the HTTP API and its parameters), `BffSubscriptionsAuth-<env-slug>` (the auth function, the session authorizer, the `/auth/*` routes and `GET /v1/identities/me`, alarms), `BffSubscriptions<Area>Routes-<env-slug>` (one per area), `BffSubscriptionsStage-<env-slug>` (deployed last), `BffSubscriptionsCloudWatch-<env-slug>` (Lambda dashboard), `GithubAccessBffSubscriptions-<env-slug>` (GitHub Actions OIDC roles: outside the `BffSubscriptions*` selector so CI never deploys the roles it runs as; deployed locally with `make deploy-github-stack-*`).
