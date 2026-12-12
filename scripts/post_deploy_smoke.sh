#!/usr/bin/env bash
set -euo pipefail

: "${API_BASE_URL:?Set API_BASE_URL to the deployed HTTPS base URL}"
BASE="${API_BASE_URL%/}"

for path in /health/live /health/ready; do
  headers="$(mktemp)"
  status="$(curl --silent --show-error --max-time 10 --output /dev/null --dump-header "$headers" --write-out '%{http_code}' "$BASE$path")"
  if [[ "$status" != "200" ]]; then
    echo "Health check failed: $path returned HTTP $status" >&2
    cat "$headers" >&2
    rm -f "$headers"
    exit 1
  fi
  if ! grep -qi '^x-request-id:' "$headers"; then
    echo "Missing x-request-id response header for $path" >&2
    rm -f "$headers"
    exit 1
  fi
  rm -f "$headers"
  echo "PASS $path"
done
