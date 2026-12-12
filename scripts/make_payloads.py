#!/usr/bin/env python3
"""Emit the manifest payload list for a build as a single-line JSON array.

Interpreted runtimes (python, node, jvm) ship one os/arch "any" payload. A
native runtime ships one payload per target platform, each a compiled binary
under payloads/<os>-<arch>. The payload SHA-256s are filled in later by
`brokoli plugins package`, not here.

Usage:
  make_payloads.py --runtime native --entrypoint hello \\
      --platforms '[{"os":"linux","arch":"amd64"},{"os":"darwin","arch":"arm64"}]'
  make_payloads.py --runtime python --entrypoint main.py --requires '{"python":">=3.9"}'
"""
import argparse
import json
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--entrypoint", required=True)
    ap.add_argument("--requires", default="{}")
    ap.add_argument("--platforms", default="[]", help="JSON array of {os,arch}; native only")
    args = ap.parse_args()

    requires = json.loads(args.requires)

    def entry(os_name: str, arch: str, path: str) -> dict:
        e = {
            "runtime": args.runtime,
            "os": os_name,
            "arch": arch,
            "path": path,
            "entrypoint": args.entrypoint,
        }
        if requires:
            e["requires"] = requires
        return e

    if args.runtime == "native":
        platforms = json.loads(args.platforms)
        if not isinstance(platforms, list) or not platforms:
            print("error: native build needs a non-empty --platforms array", file=sys.stderr)
            return 2
        payloads = [entry(p["os"], p["arch"], f"payloads/{p['os']}-{p['arch']}") for p in platforms]
    else:
        payloads = [entry("any", "any", "payloads/any-any")]

    print(json.dumps(payloads))
    return 0


if __name__ == "__main__":
    sys.exit(main())
