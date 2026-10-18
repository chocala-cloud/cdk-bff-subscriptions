---
paths:
  - "infra/**/*.py"
  - "tests/**/*.py"
  - "app.py"
  - "docs/**/*.md"
---

# Principle of least astonishment

- A function name says what it **does** and starts with its verb: `get_`, `build_`, `create_`,
  `require_`, `validate_`, `is_`, `to_`. Never a bare noun (`zone_params`, `names_of`).
- `get_*`, `is_*` and `@property` have no side effects: no writes, no calls out, no raising on a normal
  "absent".
- `validate_*` / `require_*` return `None` or raise. They never return a value the caller could ignore.
- Construct IDs are PascalCase nouns naming the resource (`WildcardCertificate`, `ZoneIdParameter`),
  never the CloudFormation type or the environment.
- Follow the idiom of the neighbouring file, even where you would write it differently. **Except when
  that idiom breaks a Never or Always of another rule:** then the rule wins, and the neighbour is not
  precedent. The existing code is left alone (`design/boy-scout.md`).
