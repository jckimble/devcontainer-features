# hledger (hledger)

Robust, intuitive plain text accounting

## Example usage

```json
"features": {
    "ghcr.io/jckimble/devcontainer-features/hledger:2": {}
}
```

## Options

| Option | Description | Type | Default |
| --- | --- | --- | --- |
| version | auto: pinned upstream on AMD64, distribution packages on ARM64; latest or exact upstream version (AMD64), apt, or apt-cli (without web). | string | `auto` |

## Notes

On AMD64, `auto` installs the checksum-verified upstream release recorded in `upstream.json`. On ARM64, it installs the distribution's hledger, hledger-ui, and hledger-web packages (which may be older than the upstream release). Debian Bookworm and Ubuntu provide all three; Debian Trixie has no hledger-web package. Use `apt-cli` explicitly for CLI/UI-only installation on distributions missing hledger-web, including ARM64 Trixie. `apt` selects the full distribution package set on either architecture. `latest` and exact upstream releases require an AMD64 binary and an upstream SHA-256 digest; older releases without a digest fail closed. hledger 2 is a major application upgrade; review upstream upgrading notes before switching from 1.x.

---

Generated from devcontainer-feature.json and NOTES.md.
