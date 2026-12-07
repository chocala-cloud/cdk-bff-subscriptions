---
paths:
  - "infra/**"
  - "app.py"
  - "cdk.json"
---

# CDK synth

- `make synth` works without AWS credentials. Never use `from_lookup`, `Fn.import_value` or any context
  lookup; read other repos' values with `StringParameter.value_for_string_parameter` (a token resolved at
  deploy time).
- Never read config from environment variables or `.envrc`: one synth builds both environments.
- `make synth` builds the artifact first (`make package`): `Code.from_asset(dist/web/package)` needs the
  directory to exist.
