#!/usr/bin/env python3
"""Check that a package is the one its descriptor names, without running it.

The package comes from a job that ran the author's code, so nothing in it is
trusted here: its manifest must carry the catalog's name and version, and the
archive must hold plain files only. Whether the files match the manifest's
hashes is checked when it is installed.

Usage: check_package.py <package.bkg> --name <name> --version <version>
"""
import argparse
import json
import sys
import tarfile

MAX_MANIFEST = 1 << 20


def problem(path: str, name: str, version: str) -> str:
    """What is wrong with the package, or an empty string."""
    manifest = None
    with tarfile.open(path, mode="r:gz") as archive:
        for member in archive:
            if not member.isreg():
                return f"{member.name!r} is not a plain file"
            if member.name.startswith("/") or ".." in member.name.split("/"):
                return f"{member.name!r} leads out of the package"
            if member.name != "manifest.json":
                continue
            if manifest is not None:
                return "there is more than one manifest.json"
            if member.size > MAX_MANIFEST:
                return f"manifest.json has {member.size} bytes"
            manifest = json.load(archive.extractfile(member))
    if not isinstance(manifest, dict):
        return "there is no manifest.json"
    if (manifest.get("name"), manifest.get("version")) != (name, version):
        return f"it is {manifest.get('name')!r} {manifest.get('version')!r}, not {name!r} {version!r}"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package")
    parser.add_argument("--name", required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    try:
        wrong = problem(args.package, args.name, args.version)
    except (OSError, tarfile.TarError, ValueError) as err:
        wrong = f"it cannot be read: {err}"
    if wrong:
        print(f"{args.package}: {wrong}", file=sys.stderr)
        return 1
    print(f"{args.package} is {args.name} {args.version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
