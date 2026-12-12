#!/usr/bin/env python3
"""Upsert a built package into the catalog index (core's ADR-016 §5 format).

The index is a flat JSON catalog that `brokoli plugins install <name> --from
community` resolves against: {"version": 1, "plugins": [{name, version,
description, archive_url, sha256}]}. One entry per name (install resolves by
name), so publishing a new version replaces that name's entry.

Usage:
  make_index.py --index index.json --name hello-py --version 0.1.0 \
      --description "..." --archive-url https://.../hello-py-0.1.0.bkg \
      --sha256 <hex>
"""
import argparse
import json
import os
import sys

INDEX_SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True, help="path to index.json (created if absent)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--archive-url", required=True)
    ap.add_argument("--sha256", required=True)
    args = ap.parse_args()

    if len(args.sha256) != 64:
        print(f"error: --sha256 must be 64 hex chars, got {len(args.sha256)}", file=sys.stderr)
        return 2

    index = {"version": INDEX_SCHEMA_VERSION, "plugins": []}
    if os.path.exists(args.index):
        with open(args.index, encoding="utf-8") as f:
            index = json.load(f)
        if index.get("version") != INDEX_SCHEMA_VERSION:
            print(f"error: existing index version {index.get('version')} != {INDEX_SCHEMA_VERSION}", file=sys.stderr)
            return 2

    entry = {
        "name": args.name,
        "version": args.version,
        "archive_url": args.archive_url,
        "sha256": args.sha256.lower(),
    }
    if args.description:
        entry["description"] = args.description

    plugins = [p for p in index.get("plugins", []) if p.get("name") != args.name]
    plugins.append(entry)
    plugins.sort(key=lambda p: p["name"])
    index["plugins"] = plugins

    with open(args.index, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)
        f.write("\n")
    print(f"index: upserted {args.name} {args.version} ({len(plugins)} plugin(s) total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
