# Git Conventions

## Branch Naming

Pattern: `[type]/AVL-XXXX-[super-short-reference]`

```
feat/AVL-18186-identity-federation
feat/AVL-18003-subscription-renewals
fix/AVL-18200-wallet-status
refactor/AVL-18100-extract-notification-adapter
```

Rules:

- Type prefix: `feat/`, `fix/`, `refactor/`, `docs/`, `chore/`
- Ticket ID: `AVL-XXXX` uppercase, immediately followed by a hyphen
- Super-short reference: lowercase, hyphen-separated, 2-4 words
- Never commit directly to `main`

## Commit Message Format

Title only (most commits):

```
[type](AVL-XXXX): [title in sentence case]
```

Title with optional body for non-trivial changes:

```
[type](AVL-XXXX): [title in sentence case]

- bullet point: what changed
- bullet point: why, if not obvious
```

### Header rules

- Separator is `: ` (colon-space), aligned with the `commit-and-push` skill
- Title in sentence case: first word capitalised, rest lowercase
- Keep under 72 characters

### Body rules (when included)

- Body is optional — use it for non-trivial changes where bullets add context
- One blank line between header and bullets
- Each bullet starts with `- `
- Describe **what** changed and **why** when not obvious
- 3-6 bullets typical

### Types

| Type       | Use for                                |
| ---------- | -------------------------------------- |
| `feat`     | New feature or behaviour               |
| `fix`      | Bug fix                                |
| `refactor` | Internal rework, no behaviour change   |
| `test`     | Adding or updating tests only          |
| `docs`     | Documentation only                     |
| `chore`    | Build, CI, dependency, tooling changes |

Use only these six. `git log` also shows **`tweak(...)`** on another work stream — it is not part of
this convention; don't copy it (use `refactor` or `chore`).

## Examples

Single-line, the common case:

```
feat(AVL-00000): Add get identity by ID endpoint
```

With body when the change deserves context:

```
feat(AVL-3): Add under-construction landing and mock mode flag

- Landing links Sign in / Sign up to the BFF login (Cognito managed login)
- NEXT_PUBLIC_MOCK_MODE skips /api/* so the apps run without the BFF
- Copy in English, forced to light mode until a dark mode is designed
```

```
test(AVL-00000): Add unit and integration tests for identity lookup

- Unit tests for GetIdentityByIdInteractor with mocked repository
- Integration test for GET /api/v1/identities/{id} endpoint
- Test factory for Identity domain objects
```

## Do NOT include

- AI-generated footers (`Co-Authored-By: Claude`, `Generated with Claude Code`, etc.)
