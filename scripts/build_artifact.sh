#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
OUT="$DIST/web"
PACKAGE="$OUT/package"
PYTHON_VERSION="$(cat "$ROOT/.python-version")"

rm -rf "$DIST"
mkdir -p "$PACKAGE/bff_subscriptions"

# Only the [project] dependencies of web and the modules it imports: --no-emit-workspace leaves out every module, web included
uv export --project "$ROOT" --package bff-subscriptions-web --frozen --no-default-groups --no-emit-workspace --quiet \
  --no-emit-package boto3 \
  --no-emit-package botocore \
  --no-emit-package s3transfer \
  --no-emit-package urllib3 \
  --no-emit-package python-dateutil \
  --no-emit-package six \
  --output-file "$OUT/requirements.txt"

# CDK zips the asset with 1980 mtimes: timestamp-based .pyc files would be recompiled on every cold start
PYC_INVALIDATION_MODE=UNCHECKED_HASH uv pip install \
  --requirements "$OUT/requirements.txt" \
  --target "$PACKAGE" \
  --python-platform aarch64-manylinux2014 \
  --python "$PYTHON_VERSION" \
  --only-binary :all: \
  --no-installer-metadata \
  --compile-bytecode \
  --quiet

# bff_subscriptions is a namespace package: never ship a bff_subscriptions/__init__.py
for module_dir in "$ROOT"/modules/*/; do
  module="$(basename "$module_dir")"
  cp -R "$module_dir/src/bff_subscriptions/$module" "$PACKAGE/bff_subscriptions/"
done
find "$PACKAGE/bff_subscriptions" -name "__pycache__" -type d -prune -exec rm -rf {} +
uv run --no-project --python "$PYTHON_VERSION" python -m compileall -q --invalidation-mode unchecked-hash "$PACKAGE/bff_subscriptions"

(cd "$PACKAGE" && zip -qrX "$OUT/bff_subscriptions_web.zip" .)
