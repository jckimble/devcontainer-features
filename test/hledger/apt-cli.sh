#!/bin/bash
set -euo pipefail
source dev-container-features-test-lib
check "hledger version" hledger --version
check "hledger-ui version" hledger-ui --version
check "CLI-only does not install hledger-web" bash -c '! command -v hledger-web'
journal=$(mktemp)
trap 'rm -f "$journal"' EXIT
printf '2026-01-01 Opening\n    assets:cash    10 USD\n    equity:opening\n' > "$journal"
check "journal parses" hledger -f "$journal" check
check "balance reports the expected account" bash -c 'hledger -f "$1" balance assets:cash | grep -q "10 USD"' _ "$journal"
reportResults
