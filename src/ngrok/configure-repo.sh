#!/bin/sh
set -eu
export DEBIAN_FRONTEND=noninteractive
arch=$(dpkg --print-architecture)
case "$arch" in amd64|arm64) ;; *) echo "Unsupported ngrok architecture: $arch" >&2; exit 1;; esac
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl
install -d -m 0755 /etc/apt/keyrings /etc/apt/sources.list.d
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl -fsSL --retry 3 https://ngrok-agent.s3.amazonaws.com/ngrok.asc -o "$tmp"
install -m 0644 "$tmp" /etc/apt/keyrings/ngrok.asc
cat > /etc/apt/sources.list.d/ngrok.sources <<EOF
Types: deb
URIs: https://ngrok-agent.s3.amazonaws.com
Suites: bookworm
Components: main
Architectures: $arch
Signed-By: /etc/apt/keyrings/ngrok.asc
EOF
apt-get update
