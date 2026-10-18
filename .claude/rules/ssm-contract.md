---
paths:
  - "infra/stacks/**"
  - "tests/infra/stacks/**"
---

# Cross-repo contract

- SSM paths are written inline where the parameter is created: `f"/avila-labs/{environment_config.env_slug}/cdk-platform-infra/<area>/<name>"` (`/avila-labs/<env-slug>/<producer-repo>/<area>/<name>`, with `env_slug` `development|production`; Secrets Manager names use the same scheme without the leading slash).
- Every published path is pinned by an exact-name assertion in the stack's test.
- Never rename or remove a published parameter without updating its consumers first. `/avila-labs/<env-slug>/cdk-platform-infra/waf/amplify-web-acl-arn` is read by web-subscriptions.
- No CloudFormation exports (`CfnOutput(export_name=...)`) for values other repos consume.
- Values between this repo's own stacks in different regions: `cross_region_references=True`.
