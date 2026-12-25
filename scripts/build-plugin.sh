#!/usr/bin/env bash
# Build a plugin's payload(s) from its checked-out source and package them.
#
#   build-plugin.sh <source checkout> <output directory>
#
# The plugin comes as environment variables, named like the workflow's inputs:
# PLUGIN_NAME, PLUGIN_VERSION, DESCRIPTION, RUNTIME, SOURCE_SUBDIR, ENTRYPOINT,
# REQUIRES_JSON, BUILD_COMMAND, PLATFORMS_JSON. BROKOLI is the brokoli CLI.
#
# An interpreted plugin has one os/arch "any" payload: its source, or what the
# build command writes. A native plugin has one per target platform, all in one
# package; install picks the host's.
set -euo pipefail

checkout="$(cd "$1" && pwd)"
mkdir -p "$2"
out="$(cd "$2" && pwd)"
here="$(cd "$(dirname "$0")" && pwd)"
src="$checkout/${SOURCE_SUBDIR:-.}"
staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT

# So that two builds of one commit are the same: no build path in a Go binary,
# and one date for the tools that take it from here.
export GOFLAGS="${GOFLAGS:--trimpath}"
SOURCE_DATE_EPOCH="$(git -C "$checkout" log -1 --format=%ct)"
export SOURCE_DATE_EPOCH

if [ "$RUNTIME" = native ]; then
  if [ -z "${BUILD_COMMAND:-}" ]; then echo "native plugin needs a build.command" >&2; exit 2; fi
  host="$(go env GOHOSTOS)-$(go env GOHOSTARCH)"
  while read -r os arch; do
    payload="$staging/payloads/$os-$arch"
    mkdir -p "$payload"
    echo "Building for $os/$arch"
    (cd "$src" && GOOS="$os" GOARCH="$arch" TARGET_OS="$os" TARGET_ARCH="$arch" PAYLOAD_DIR="$payload" bash -c "$BUILD_COMMAND" </dev/null)
    if [ ! -e "$payload/$ENTRYPOINT" ]; then
      echo "build.command did not produce '$ENTRYPOINT' for $os/$arch" >&2
      exit 2
    fi
  done < <(python3 -c 'import json, os
for p in json.loads(os.environ["PLATFORMS_JSON"]): print(p["os"], p["arch"])')
  # The node types come from running the plugin's spec here.
  if [ ! -e "$staging/payloads/$host/$ENTRYPOINT" ]; then
    echo "native plugin must target the platform it is built on ($host), so that its spec can run" >&2
    exit 2
  fi
  spec_payload="payloads/$host"
else
  payload="$staging/payloads/any-any"
  mkdir -p "$payload"
  if [ -n "${BUILD_COMMAND:-}" ]; then
    (cd "$src" && PAYLOAD_DIR="$payload" bash -c "$BUILD_COMMAND" </dev/null)
  else
    cp -r "$src"/. "$payload"/
    rm -rf "$payload/.git"
  fi
  spec_payload="payloads/any-any"
fi

payloads="$(python3 "$here/make_payloads.py" --runtime "$RUNTIME" --entrypoint "$ENTRYPOINT" \
  --requires "${REQUIRES_JSON:-{\}}" --platforms "${PLATFORMS_JSON:-[]}")"
requires=()
while IFS= read -r line; do requires+=(--spec-requires "$line"); done < <(python3 -c 'import json, os
for k, v in json.loads(os.environ.get("REQUIRES_JSON") or "{}").items(): print(f"{k}={v}")')

bash "$here/package-plugin.sh" --brokoli "$BROKOLI" --staging-dir "$staging" \
  --name "$PLUGIN_NAME" --version "$PLUGIN_VERSION" --description "${DESCRIPTION:-}" \
  --payloads-json "$payloads" --spec-runtime "$RUNTIME" --spec-entrypoint "$ENTRYPOINT" \
  --spec-payload-path "$spec_payload" ${requires[@]+"${requires[@]}"} --out-dir "$out"
