#!/usr/bin/env python3
"""Deterministically generate feature usage docs from their metadata."""
import json
from pathlib import Path

for path in sorted(Path("src").glob("*/devcontainer-feature.json")):
    data = json.loads(path.read_text())
    name, feature, version = data["name"], data["id"], data["version"]
    major = version.split(".")[0]
    lines = [
        f"# {name} ({feature})", "", data["description"], "",
        "## Example usage", "", "```json", '"features": {',
        f'    "ghcr.io/jckimble/devcontainer-features/{feature}:{major}": {{}}',
        "}", "```", "", "## Options", "",
        "| Option | Description | Type | Default |",
        "| --- | --- | --- | --- |",
    ]
    for key, option in data.get("options", {}).items():
        lines.append(f'| {key} | {option["description"]} | {option["type"]} | `{option["default"]}` |')
    notes = path.with_name("NOTES.md")
    if notes.exists():
        lines += ["", "## Notes", "", notes.read_text().strip()]
    lines += ["", "---", "", "Generated from devcontainer-feature.json and NOTES.md.", ""]
    path.with_name("README.md").write_text("\n".join(lines))
