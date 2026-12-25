#!/usr/bin/env bash
# Put a published package into the catalog's index.json and push it.
#
#   publish-index.sh <package.bkg>
#
# Runs in the catalog's checkout. Before each push the entry is put into the
# newest index of the branch, so that builds of different plugins do not drop
# each other's.
# Needs PLUGIN_NAME, PLUGIN_VERSION, DESCRIPTION, GITHUB_REPOSITORY, GITHUB_REF_NAME.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
sha="$(sha256sum "$1" | cut -d' ' -f1)"
tag="$PLUGIN_NAME-$PLUGIN_VERSION"
url="https://github.com/$GITHUB_REPOSITORY/releases/download/$tag/$tag.bkg"

git config user.name "brokoli-catalog[bot]"
git config user.email "catalog@users.noreply.github.com"
for attempt in 1 2 3 4 5; do
  git fetch -q origin "$GITHUB_REF_NAME"
  git reset -q --hard FETCH_HEAD
  python3 "$here/make_index.py" --index index.json --name "$PLUGIN_NAME" --version "$PLUGIN_VERSION" \
    --description "${DESCRIPTION:-}" --archive-url "$url" --sha256 "$sha"
  git add index.json
  if git diff --cached --quiet -- index.json; then
    echo "index.json is up to date"
    exit 0
  fi
  git commit -qm "catalog: publish $PLUGIN_NAME $PLUGIN_VERSION"
  if git push -q origin "HEAD:$GITHUB_REF_NAME"; then
    echo "index.json is updated"
    exit 0
  fi
  echo "The branch has moved (attempt $attempt)"
done
echo "could not update the index" >&2
exit 1
