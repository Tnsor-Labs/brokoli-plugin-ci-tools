#!/usr/bin/env bash
# Publish a package, its SHA-256 and its signature (if there is one) as a
# release of the catalog.
#
#   publish-release.sh <package.bkg>
#
# A version that was published stays as it is: servers may have pinned its
# digest. Publishing the same package again only adds what is missing.
# Needs PLUGIN_NAME, PLUGIN_VERSION, GITHUB_REPOSITORY, GITHUB_SHA, GH_TOKEN.
set -euo pipefail

bkg="$1"
tag="$PLUGIN_NAME-$PLUGIN_VERSION"
sha="$(sha256sum "$bkg" | cut -d' ' -f1)"
printf '%s' "$sha" > "$bkg.sha256"
files=("$bkg" "$bkg.sha256")
if [ -e "$bkg.sig" ]; then files+=("$bkg.sig"); fi

if ! assets="$(gh release view "$tag" --repo "$GITHUB_REPOSITORY" --json assets --jq '.assets[].name' 2>/dev/null)"; then
  gh release create "$tag" "${files[@]}" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" \
    --title "$tag" --notes "Built from the descriptor plugins/$PLUGIN_NAME/descriptor.yml."
  echo "Published $tag ($sha)"
  exit 0
fi

has() { grep -qxF "$(basename "$1")" <<<"$assets"; }

if has "$bkg"; then
  before="$(mktemp -d)"
  trap 'rm -rf "$before"' EXIT
  gh release download "$tag" --repo "$GITHUB_REPOSITORY" --pattern "$(basename "$bkg")" --dir "$before"
  published="$(sha256sum "$before/$(basename "$bkg")" | cut -d' ' -f1)"
  if [ "$published" != "$sha" ]; then
    echo "::error::$PLUGIN_NAME $PLUGIN_VERSION is published already, with other contents ($published, now $sha). Raise the version in the descriptor."
    exit 1
  fi
fi
for file in "${files[@]}"; do
  if ! has "$file"; then
    gh release upload "$tag" "$file" --repo "$GITHUB_REPOSITORY"
    echo "Added $(basename "$file") to $tag"
  fi
done
echo "$tag is published ($sha)"
