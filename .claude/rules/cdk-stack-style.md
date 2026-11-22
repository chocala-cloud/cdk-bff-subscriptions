---
paths:
  - "infra/stacks/**"
---

# CDK stack style

- Stacks read top to bottom: `__init__` shows the steps in order. A long feature may move to one private
  method that builds that whole feature (`_create_web_client()` creates the app client and its managed
  login branding), called from `__init__` in its place.
- Inside the stack or that method, declare each resource explicitly, top to bottom: every Lambda, route,
  alarm and parameter is its own declaration with its properties visible. No helper modules for
  one-liners, no loops over tuples of (id, name, value), no builder function per item.
- A custom construct or helper only at the third occurrence of the same shape, counted across stacks, and
  only if the call site stays easier to read than the repetition (`design/simplicity.md`).
- Never change a deployed construct ID or `function_name` when refactoring: CloudFormation would replace
  the resource, a replaced table or app client loses what it holds, and a replaced HTTP API or authorizer
  changes the IDs other repos route with. A refactor is proven by an unchanged `make diff-prod`.
