# Ngrok (ngrok)

A tunneling, reverse proxy for developing and understanding networked, HTTP services

## Example usage

```json
"features": {
    "ghcr.io/jckimble/devcontainer-features/ngrok:3": {}
}
```

## Options

| Option | Description | Type | Default |
| --- | --- | --- | --- |
| version | auto: tested pinned ngrok release; stable/latest: current APT candidate; or exact agent version. | string | `auto` |

## Notes

Uses the official signed ngrok APT repository for AMD64 and ARM64. `auto` requests the tested agent version in `upstream.json`; `stable` and `latest` use the current repository candidate. Exact versions require the vendor to retain the matching package. No account credentials or tunnels are configured by this feature.

---

Generated from devcontainer-feature.json and NOTES.md.
