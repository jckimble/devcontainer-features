#!/bin/sh
set -eu
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive
sh ./configure-repo.sh
apt-get install -y --no-install-recommends jq
version=${VERSION:-auto}
case "$version" in
    auto) version=$(jq -er .version upstream.json) ;;
    stable|latest) version=latest ;;
esac
if [ "$version" = latest ]; then
    apt-get install -y --no-install-recommends ngrok
else
    printf '%s\n' "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || { echo "Invalid ngrok release: $version" >&2; exit 1; }
    # Allow Debian package revisions/epochs while matching the requested agent version.
    package_version=$(apt-cache madison ngrok | awk -F'|' -v wanted="$version" '{ v=$2; gsub(/^[ \t]+|[ \t]+$/, "", v); u=v; sub(/^[0-9]+:/,"",u); sub(/-.*/, "",u); if (u==wanted) { print v; exit } }')
    [ -n "$package_version" ] || { echo "ngrok $version is not available in the signed upstream APT repository" >&2; apt-cache policy ngrok >&2; exit 1; }
    apt-get install -y --no-install-recommends "ngrok=$package_version"
fi
rm -rf /var/lib/apt/lists/*
ngrok version
