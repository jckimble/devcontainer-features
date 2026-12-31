#!/bin/sh
set -eu
cd "$(dirname "$0")"
export DEBIAN_FRONTEND=noninteractive
arch=$(dpkg --print-architecture)
version=${VERSION:-auto}
case "$arch" in
    amd64|arm64) ;;
    *) echo "Unsupported hledger architecture: $arch" >&2; exit 1 ;;
esac
if [ "$version" = apt ] || [ "$version" = apt-cli ] || { [ "$arch" = arm64 ] && [ "$version" = auto ]; }; then
    apt-get update
    if [ "$version" = apt-cli ]; then
        apt-get install -y --no-install-recommends hledger hledger-ui
    else
        if ! apt-cache show hledger-web >/dev/null 2>&1; then
            echo "This distribution lacks hledger-web. Choose version=apt-cli for the CLI/UI or use Debian Bookworm/Ubuntu for all three binaries." >&2
            exit 1
        fi
        apt-get install -y --no-install-recommends hledger hledger-ui hledger-web
    fi
    rm -rf /var/lib/apt/lists/*
    hledger --version
    exit 0
fi
if [ "$arch" != amd64 ]; then
    echo 'Upstream Linux releases have no ARM64 binary; use auto, apt or apt-cli.' >&2
    exit 1
fi
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl jq tar gzip libgmp10
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
pinned=$(jq -er .version upstream.json)
if [ "$version" = auto ] || [ "$version" = "$pinned" ]; then
    version=$pinned
    digest=$(jq -er .sha256 upstream.json)
else
    case "$version" in
        latest) endpoint=latest ;;
        *) printf '%s\n' "$version" | grep -Eq '^[0-9]+\.[0-9]+(\.[0-9]+)?$' || { echo 'Invalid hledger version' >&2; exit 1; }; endpoint="tags/$version" ;;
    esac
    curl -fsSL --retry 3 "https://api.github.com/repos/hledgerorg/hledger/releases/$endpoint" > "$tmp/release.json"
    version=$(jq -er .tag_name "$tmp/release.json")
    digest=$(jq -er '.assets[] | select(.name=="hledger-linux-x64.tar.gz") | .digest | select(startswith("sha256:")) | sub("^sha256:";"")' "$tmp/release.json")
fi
printf '%s\n' "$version" | grep -Eq '^[0-9]+\.[0-9]+(\.[0-9]+)?$'
printf '%s\n' "$digest" | grep -Eq '^[0-9a-f]{64}$'
curl -fsSL --retry 3 "https://github.com/hledgerorg/hledger/releases/download/$version/hledger-linux-x64.tar.gz" -o "$tmp/hledger.tar.gz"
printf '%s  %s\n' "$digest" "$tmp/hledger.tar.gz" | sha256sum -c -
tar -xzf "$tmp/hledger.tar.gz" -C "$tmp" hledger hledger-ui hledger-web
install -m 0755 "$tmp/hledger" "$tmp/hledger-ui" "$tmp/hledger-web" /usr/local/bin/
rm -rf /var/lib/apt/lists/*
hledger --version
