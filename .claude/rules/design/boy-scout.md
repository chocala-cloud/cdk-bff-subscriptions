---
paths:
  - "infra/**/*.py"
  - "tests/**/*.py"
  - "app.py"
  - "docs/**/*.md"
---

# Boy scout rule, bounded

## Production code

- Improve **only inside the function or resource declaration you are already changing**: a clearer
  name, a guard clause, a named variable.
- Never reformat, reorder or rename outside it. Diffs are reviewed side by side.
- Never rename a construct ID as a cleanup: CloudFormation replaces the resource
  (`cdk-stack-style.md`).
- Anything worth fixing outside it is listed in the PR notes, not fixed.

## Tests: leave them better

- For every stack or config module you touch, its tests cover the behaviour you changed.
- If a touched module has no test for the changed behaviour, add it.
- Surviving mutants in a touched module are killed with a test or justified in the PR
  (`generate-infra-tests` § Mutation testing).
