---
paths:
  - "infra/stacks/**"
  - "tests/infra/stacks/**"
---

# Cross-repo contract

- SSM paths are written inline where the parameter is created:
  `f"/avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/<area>/<name>"` — the producer is this
  repo. `api-url` predates the areas and keeps its path. Secrets Manager names and KMS aliases are
  `avila-labs/<env-slug>/cdk-bff-subscriptions/<name>`.
- Every published path is pinned by an exact-equality assertion in its stack's test, and every path the
  stack reads by an exact set of the stack's SSM parameter defaults.
- Never rename or remove a published parameter without updating its consumers first.
- No CloudFormation exports (`CfnOutput(export_name=...)`) for values other repos consume.

| Direction | Path                                                                         | Consumer / producer |
| --------- | ---------------------------------------------------------------------------- | ------------------- |
| publishes | `/avila-labs/<env-slug>/cdk-bff-subscriptions/api-url`                       | web-subscriptions   |
| publishes | `/avila-labs/<env-slug>/cdk-bff-subscriptions/web-api/api-id`                | cdk-modulith-core   |
| publishes | `/avila-labs/<env-slug>/cdk-bff-subscriptions/web-api/session-authorizer-id` | cdk-modulith-core   |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/cognito/domain`                   | cdk-platform-infra  |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/cognito/issuer-url`               | cdk-platform-infra  |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/cognito/user-pool-id`             | cdk-platform-infra  |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/dns/zone-name`                    | cdk-platform-infra  |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/waf/origin-verify-mode`           | cdk-platform-infra  |
| reads     | `/avila-labs/<env-slug>/cdk-platform-infra/waf/origin-verify-secret-name`    | cdk-platform-infra  |
