---
paths:
  - "infra/**/*.py"
  - "tests/**/*.py"
  - "app.py"
  - "docs/**/*.md"
---

# Simplicity: KISS, DRY, WET

## KISS

The simplest code that satisfies the request. No config field, flag, parameter, construct or error
handling for a case nobody asked for. A config field exists because dev and prod genuinely differ in
it.

## DRY and WET: the rule of three

- First and second occurrence: write it out (WET). Repetition you can read beats indirection you have
  to open. In a stack, two similar resources are two explicit declarations
  (`cdk-stack-style.md`).
- Third occurrence: extract it (DRY) into a function or a custom construct, with a verb-first name.
  **Count across files**: the same shape in three stacks is three occurrences.
- **Tie-breaker:** if the extraction makes the call site harder to read than the repetition, WET wins,
  even at three.
- Extraction names a step; it never hides one. A chain of helpers, each doing a third of one step, is
  not an extraction.

```python
# ❌ extracted at the second use: the reader opens a helper to learn one parameter
_publish(self, "ZoneIdParameter", "dns/zone-id", environment_config.zone.zone_id)

# ✅ declared where it applies, the path visible at the call site
ssm.StringParameter(
    self,
    "ZoneIdParameter",
    parameter_name=f"/avila-labs/{environment_config.env_slug}/cdk-platform-infra/dns/zone-id",
    string_value=environment_config.zone.zone_id,
)
```
