---
paths:
  - "infra/stacks/**"
  - "app.py"
---

# CDK resources

- Stateful resources (User Pool) keep `RemovalPolicy.RETAIN` and deletion protection in every environment.
- CloudFront-scope resources (certificates for CloudFront or Cognito custom domains, `CLOUDFRONT` web ACLs) go only in `PlatformGlobalStack` (us-east-1).
- Every stack tags itself with `Project`, `Environment` (`environment_config.env`: `DEVELOPMENT|PRODUCTION`) and `ManagedBy` (three `Tags.of(self).add(...)` lines).
- Stack names use the slug: `Platform-<env-slug>` (DNS delegation, SSM contract), `PlatformGlobal-<env-slug>` (us-east-1: certificate, web ACL, origin secret), `PlatformAuth-<env-slug>` (Cognito user pool and its SES identity: stateful, kept apart from the stateless stacks).
