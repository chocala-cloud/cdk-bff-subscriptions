---
paths:
  - "infra/stacks/**"
---

# CDK stack style

- Stacks read top to bottom: `__init__` shows the steps in order. A long feature may move to one private method that builds that whole feature (e.g. `_add_amplify_web_acl()` creates the IP sets, the web ACL and its SSM parameter), called from `__init__` in its place.
- Inside the stack or that method, declare each resource explicitly, top to bottom. No helper modules for one-liners, no loops over tuples of (id, name, value), no builder function per item (one per WAF rule, one per parameter).
- A custom construct or helper only at the third occurrence of the same shape, counted across stacks (`design/simplicity.md`, rule of three).
- Never change a deployed construct ID when refactoring: CloudFormation would replace the resource. A refactor is proven by an unchanged `make diff-prod`.
