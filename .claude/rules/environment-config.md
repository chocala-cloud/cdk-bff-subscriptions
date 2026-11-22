---
paths:
  - "infra/config/**"
  - "tests/infra/config/**"
---

# Environment config

- Accounts and regions live only in `infra/config/environments.py`. No such literals in stacks.
- Config types are `@dataclass(frozen=True)`.
- A field exists only if dev and prod differ in it; otherwise it is a constant in the stack.
- A new config field validates in `__post_init__`, raises `ValueError`, and gets a test for the rejection.
