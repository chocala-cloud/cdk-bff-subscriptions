---
paths:
  - "infra/config/**"
  - "tests/infra/config/**"
---

# Environment config

- Accounts, regions, zone IDs and name servers live only in `infra/config/environments.py`. No such literals in stacks or constructs.
- Config types are `@dataclass(frozen=True)`.
- A new config field validates in `__post_init__`, raises `ValueError`, and gets a test for the rejection.
