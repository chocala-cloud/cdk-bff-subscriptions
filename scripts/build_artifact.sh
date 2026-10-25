#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
PACKAGE="$DIST/package"
PYTHON_VERSION="$(cat "$ROOT/.python-version")"

rm -rf "$DIST"
mkdir -p "$PACKAGE"

# Only [project] dependencies: --no-dev would still export the infra and test default groups (aws-cdk-lib, pytest)
uv export --project "$ROOT" --frozen --no-default-groups --no-emit-project --quiet --output-file "$DIST/requirements.txt"

uv pip install \
  --requirements "$DIST/requirements.txt" \
  --target "$PACKAGE" \
  --python-platform aarch64-manylinux2014 \
  --python "$PYTHON_VERSION" \
  --only-binary :all: \
  --no-installer-metadata \
  --no-compile-bytecode \
  --quiet

cp -R "$ROOT/src/bff_subscriptions" "$PACKAGE/"
find "$PACKAGE/bff_subscriptions" -name "__pycache__" -type d -prune -exec rm -rf {} +

(cd "$PACKAGE" && zip -qrX "$DIST/bff_subscriptions.zip" .)
