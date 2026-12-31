#!/bin/bash
set -euo pipefail
source dev-container-features-test-lib
check "ngrok version" ngrok version
check "ngrok HTTP command" ngrok http --help
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf 'version: "3"\nagent: {}\n' > "$tmp/ngrok.yml"
check "ngrok config validation" ngrok config check --config "$tmp/ngrok.yml"
reportResults
