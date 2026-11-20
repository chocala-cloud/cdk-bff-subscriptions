#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
PACKAGE="$DIST/package"
PYTHON_VERSION="$(cat "$ROOT/.python-version")"

rm -rf "$DIST"
mkdir -p "$PACKAGE"

# Only [project] dependencies: --no-dev would still export the infra and test default groups (aws-cdk-lib, pytest)
uv export --project "$ROOT" --frozen --no-default-groups --no-emit-project --quiet \
  --no-emit-package boto3 \
  --no-emit-package botocore \
  --no-emit-package s3transfer \
  --no-emit-package urllib3 \
  --no-emit-package python-dateutil \
  --no-emit-package six \
  --output-file "$DIST/requirements.txt"

# CDK zips the asset with 1980 mtimes: timestamp-based .pyc files would be recompiled on every cold start
PYC_INVALIDATION_MODE=UNCHECKED_HASH uv pip install \
  --requirements "$DIST/requirements.txt" \
  --target "$PACKAGE" \
  --python-platform aarch64-manylinux2014 \
  --python "$PYTHON_VERSION" \
  --only-binary :all: \
  --no-installer-metadata \
  --compile-bytecode \
  --quiet

cp -R "$ROOT/src/bff_subscriptions" "$PACKAGE/"
find "$PACKAGE/bff_subscriptions" -name "__pycache__" -type d -prune -exec rm -rf {} +
uv run --no-project --python "$PYTHON_VERSION" python -m compileall -q --invalidation-mode unchecked-hash "$PACKAGE/bff_subscriptions"

(cd "$PACKAGE" && zip -qrX "$DIST/bff_subscriptions.zip" .)
