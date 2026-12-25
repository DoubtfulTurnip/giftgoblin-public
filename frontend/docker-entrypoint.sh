#!/bin/sh
set -eu

: "${API_URL:=http://localhost:8001}"

envsubst '${API_URL}' < /usr/share/nginx/html/config.template.js > /usr/share/nginx/html/config.js

mkdir -p /usr/share/nginx/html/.well-known
fingerprints=""
for fp in $(printf '%s' "${ANDROID_CERT_SHA256:-}" | tr ',' ' '); do
  case "$fp" in
    *[!0-9A-Fa-f:]*) continue ;;
  esac
  fingerprints="${fingerprints:+$fingerprints,}\"$fp\""
done
package_name="${ANDROID_PACKAGE_NAME:-}"
# An optional app association must use the deployer's own package identifier.
if [ -n "$fingerprints" ] && printf '%s' "$package_name" | grep -Eq '^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$'; then
  printf '[{"relation":["delegate_permission/common.handle_all_urls"],"target":{"namespace":"android_app","package_name":"%s","sha256_cert_fingerprints":[%s]}}]\n' "$package_name" "$fingerprints" > /usr/share/nginx/html/.well-known/assetlinks.json
else
  printf '[]\n' > /usr/share/nginx/html/.well-known/assetlinks.json
fi
