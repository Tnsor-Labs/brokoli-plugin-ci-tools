#!/usr/bin/env bash
# Package a built plugin into a signed-ready .bkg and upsert the catalog index.
#
# Preconditions: the payload tree(s) are already built and placed inside
# --staging-dir at the paths named in --payloads-json. This runs the
# brokoli-specific steps that are identical in CI and locally:
#
#   1. derive node types by running the plugin's own spec (brokoli plugins spec),
#   2. synthesize the staging manifest.json (spec node types + catalog identity),
#   3. build and self-verify the .bkg (brokoli plugins package --verify),
#   4. upsert the catalog index entry (when --archive-url is given).
#
# It does not check out source, set up runtimes, sign, or upload — those are the
# workflow's job around this script.
set -euo pipefail

BROKOLI="" STAGING="" NAME="" VERSION="" DESCRIPTION="" PAYLOADS_JSON=""
SPEC_RUNTIME="" SPEC_ENTRYPOINT="" SPEC_PAYLOAD_PATH="" OUT_DIR="." ARCHIVE_URL=""
declare -a SPEC_REQUIRES=()

while [ $# -gt 0 ]; do
  case "$1" in
    --brokoli) BROKOLI="$2"; shift 2 ;;
    --staging-dir) STAGING="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --description) DESCRIPTION="$2"; shift 2 ;;
    --payloads-json) PAYLOADS_JSON="$2"; shift 2 ;;
    --spec-runtime) SPEC_RUNTIME="$2"; shift 2 ;;
    --spec-entrypoint) SPEC_ENTRYPOINT="$2"; shift 2 ;;
    --spec-payload-path) SPEC_PAYLOAD_PATH="$2"; shift 2 ;;
    --spec-requires) SPEC_REQUIRES+=("$2"); shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --archive-url) ARCHIVE_URL="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

for req in BROKOLI STAGING NAME VERSION PAYLOADS_JSON SPEC_RUNTIME SPEC_ENTRYPOINT SPEC_PAYLOAD_PATH; do
  if [ -z "${!req}" ]; then echo "missing required --${req,,} (var $req)" >&2; exit 2; fi
done

here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT_DIR"

# 1. Derive node types from the plugin itself. It runs in a copy, since what it
# writes next to itself (Python's __pycache__) does not belong in the package.
spec_dir="$(mktemp -d)"
trap 'rm -rf "$spec_dir"' EXIT
cp -r "$STAGING/$SPEC_PAYLOAD_PATH"/. "$spec_dir"/
spec_cmd=("$BROKOLI" plugins spec "$spec_dir" --runtime "$SPEC_RUNTIME" --entrypoint "$SPEC_ENTRYPOINT")
for r in ${SPEC_REQUIRES[@]+"${SPEC_REQUIRES[@]}"}; do
  spec_cmd+=(--requires "$r")
done
echo "+ ${spec_cmd[*]}"
"${spec_cmd[@]}" > "$STAGING/spec.json"

# 2. Synthesize the staging manifest (spec node types + catalog identity).
python3 "$here/synthesize_manifest.py" \
  --spec "$STAGING/spec.json" \
  --name "$NAME" --version "$VERSION" --description "$DESCRIPTION" \
  --payloads "$PAYLOADS_JSON" > "$STAGING/manifest.json"
rm -f "$STAGING/spec.json"

# 3. Build and self-verify the package.
bkg="$OUT_DIR/${NAME}-${VERSION}.bkg"
echo "+ $BROKOLI plugins package $STAGING --out $bkg --verify"
package_out="$("$BROKOLI" plugins package "$STAGING" --out "$bkg" --verify)"
echo "$package_out"
sha="$(printf '%s\n' "$package_out" | awk '/SHA-256:/ {print $2; exit}')"
if [ "${#sha}" -ne 64 ]; then echo "could not read archive SHA-256 from package output" >&2; exit 1; fi
printf '%s' "$sha" > "$bkg.sha256"
echo "Wrote $bkg ($sha)"

# 4. Upsert the catalog index when we know where the archive will live.
if [ -n "$ARCHIVE_URL" ]; then
  python3 "$here/make_index.py" \
    --index "$OUT_DIR/index.json" \
    --name "$NAME" --version "$VERSION" --description "$DESCRIPTION" \
    --archive-url "$ARCHIVE_URL" --sha256 "$sha"
fi
