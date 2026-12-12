#!/usr/bin/env python3
"""Synthesize a .bkg staging manifest.json from a plugin's own spec.

The build runs `brokoli plugins spec` on a built payload to learn the plugin's
node types and config schema (ADR-016: the manifest must agree with spec), then
this merges that with the catalog identity (name/version from the descriptor)
and the payload list to produce the manifest.json that `brokoli plugins package`
consumes. The payload SHA-256s are filled in by `plugins package`, not here.

Usage:
  synthesize_manifest.py --spec spec.json --name hello-py --version 0.1.0 \
      [--description "..."] --payloads '[{"runtime":"python","os":"any",\
      "arch":"any","path":"payloads/py","entrypoint":"main.py",\
      "requires":{"python":">=3.8"}}]'
"""
import argparse
import json
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="path to `plugins spec` JSON output")
    ap.add_argument("--name", required=True, help="catalog plugin name (authoritative identity)")
    ap.add_argument("--version", required=True, help="catalog plugin version")
    ap.add_argument("--description", default="")
    ap.add_argument("--payloads", required=True, help="JSON array of payload objects (no sha256)")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)

    payloads = json.loads(args.payloads)
    if not isinstance(payloads, list) or not payloads:
        print("error: --payloads must be a non-empty JSON array", file=sys.stderr)
        return 2

    node_types = spec.get("node_types")
    if not node_types:
        print("error: plugin spec declares no node_types", file=sys.stderr)
        return 2

    manifest = {
        "protocol_version": spec.get("protocol_version", 1),
        "name": args.name,
        "version": args.version,
        "packaging_version": 1,
        "node_types": node_types,
        "payloads": payloads,
    }
    if args.description:
        manifest["description"] = args.description
    elif spec.get("description"):
        manifest["description"] = spec["description"]
    if spec.get("config_schema") is not None:
        manifest["config_schema"] = spec["config_schema"]

    json.dump(manifest, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
