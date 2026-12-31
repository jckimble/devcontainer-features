#!/usr/bin/env python3
"""Update only pinned upstream releases and the corresponding feature versions."""
import argparse
import json
import re
from pathlib import Path

SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

def version_tuple(value):
    if not SEMVER.fullmatch(value):
        raise ValueError(f"Unexpected stable version: {value}")
    return tuple(map(int, value.split(".")))

def upstream_hledger(release):
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Not a stable hledger release")
    version = release["tag_name"]
    version_tuple(version)
    asset = next(a for a in release["assets"] if a["name"] == "hledger-linux-x64.tar.gz")
    digest = asset["digest"].removeprefix("sha256:")
    if not SHA256.fullmatch(digest):
        raise ValueError("Missing upstream SHA-256 digest")
    return {"version": version, "sha256": digest}

def upstream_ngrok(candidate):
    # APT package versions can include an epoch and Debian revision.
    version = candidate.split(":")[-1].split("-")[0]
    version_tuple(version)
    return {"version": version}

def write_json(path, data):
    path.write_text(json.dumps(data, indent=4) + "\n")

def update(root, feature, new):
    directory = root / "src" / feature
    pin_path = directory / "upstream.json"
    meta_path = directory / "devcontainer-feature.json"
    old = json.loads(pin_path.read_text())
    current = version_tuple(old["version"])
    proposed = version_tuple(new["version"])
    if proposed < current:
        raise ValueError(f"Refusing downgrade of {feature}: {old['version']} -> {new['version']}")
    if proposed == current:
        if old != new:
            raise ValueError(f"Upstream asset changed without version increment: {feature}")
        return False
    meta = json.loads(meta_path.read_text())
    major, minor, patch = version_tuple(meta["version"])
    # Major upstream upgrades get a new feature major; preserve existing major tags.
    meta["version"] = f"{major+1}.0.0" if proposed[0] != current[0] else f"{major}.{minor}.{patch+1}"
    options = meta["options"]["version"]["proposals"]
    meta["options"]["version"]["proposals"] = [new["version"] if v == old["version"] else v for v in options]
    write_json(pin_path, new)
    write_json(meta_path, meta)
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hledger-release", type=Path, required=True)
    parser.add_argument("--ngrok-candidate", required=True)
    args = parser.parse_args()
    root = Path(".")
    updated = [
        update(root, "hledger", upstream_hledger(json.loads(args.hledger_release.read_text()))),
        update(root, "ngrok", upstream_ngrok(args.ngrok_candidate)),
    ]
    print("Updated upstream pins." if any(updated) else "Upstream pins current.")

if __name__ == "__main__":
    main()
