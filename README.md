# Dev Container / Codespaces Features

Reusable tools for my development containers and Codespaces. Both features remain available in GHCR.

| Feature | Usage | Supported architecture |
| --- | --- | --- |
| [hledger](src/hledger/README.md) | `ghcr.io/jckimble/devcontainer-features/hledger:2` | AMD64 upstream binary; ARM64 Bookworm/Ubuntu distribution packages; Trixie CLI/UI option |
| [ngrok](src/ngrok/README.md) | `ghcr.io/jckimble/devcontainer-features/ngrok:3` | AMD64 and ARM64 |

Each feature has a tested application pin in `upstream.json`, a separate semantic feature version, and documented installation options. Exact past versions remain subject to upstream artifact availability.

## Automation

- Every day, **Check upstream releases** checks hledger's stable GitHub release and ngrok's signed APT repository and creates an update PR when either pin advances. The update script rejects downgrades and changes to an existing checksum.
- **CI - Test Features** validates metadata, scripts, generated docs, functional tests and alternate options. The default feature tests run natively on AMD64 and ARM64 against Debian, Ubuntu and the VS Code Ubuntu base image. Failures block publishing.
- **Merge tested dependency updates** merges trusted bot PRs only when the successful CI run matches their exact head and main is current. It explicitly dispatches the main workflow after merging so GitHub token event filtering doesn't skip publication.
- Successful main runs publish new feature versions to GHCR. A weekly main run catches upstream breakage and retries publication if needed. Dependabot monitors GitHub Actions and devcontainer dependencies.

For automated PR creation, enable **Allow GitHub Actions to create and approve pull requests** in repository Settings → Actions → General. The workflow needs repository write, pull-request write and Actions write permissions; publishing also needs package write. No personal access token is required. If a feature update fails tests or a PR cannot merge, it remains open for review.

Run tests locally with the Dev Container CLI:

```sh
devcontainer features test .
python3 -m unittest discover -s scripts -p 'test_*.py'
python3 scripts/generate-docs.py
```

Change a feature's version whenever its packaged contents change. Generated READMEs are checked in CI; edit metadata or NOTES.md and regenerate them rather than editing the generated text directly.
