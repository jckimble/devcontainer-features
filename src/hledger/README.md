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
| version | auto: pinned upstream on AMD64, distribution packages on ARM64; latest (AMD64), apt, or exact upstream version (AMD64). | string | `auto` |

## Notes

On AMD64, `auto` installs the checksum-verified upstream release recorded in `upstream.json`. On ARM64, it installs the distribution's hledger, hledger-ui, and hledger-web packages (which may be older than the upstream release). `apt` selects distribution packages on either architecture. `latest` and exact upstream releases require an AMD64 binary and an upstream SHA-256 digest; older releases without a digest fail closed. hledger 2 is a major application upgrade; review upstream upgrading notes before switching from 1.x.

---

Generated from devcontainer-feature.json and NOTES.md.
