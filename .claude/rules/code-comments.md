---
paths:
  - "**/*.py"
  - "docs/**/*.md"
---

# Code comments

Default to **no comment**. Express intent through names, small functions and types. A comment is a
last resort for what the code genuinely cannot say.

## Never write

- Comments that restate the code (`# import the hosted zone` above `from_hosted_zone_attributes`).
- Docstrings that repeat the signature in prose, or `Args:` / `Returns:` sections that add nothing
  beyond the parameter names.
- Rationale, decision history, or "why we chose X over Y". That belongs in the PR description or in
  `docs/`, not in the source.
- Instructions for humans (`# to redeploy, run …`). Put runbooks in the README or the PR.
- Commented-out code. Delete it; git remembers.

## The only comment that earns its place

A short warning where an obvious "improvement" would introduce a real defect, stating the
**consequence**, not the history:

```python
# Feature flags from cdk.json, so the tests assert the template that gets deployed
context: dict[str, Any] = json.loads(_CDK_JSON.read_text())["context"]
```

## Limits

- A comment longer than **3 lines** is almost always in the wrong place.
- Stacks and config modules should be near zero comments.
- One warning comment per function at most.

## Tests

Test names carry the intent (`test_parent_zone_delegates_the_child_zone`); they need no docstring.
`# arrange`, `# act`, `# assert` markers are allowed when they help to read a longer test. Any other
comment flags a non-obvious trap, in one line.
