# brokoli-plugin-ci-tools

Reusable, pinned CI for building [Brokoli](https://github.com/Tnsor-Labs/brokoli)
community plugins from pinned source.

A plugin author never uploads a binary. They submit a descriptor to
[`brokoli-community-plugins`](https://github.com/Tnsor-Labs/brokoli-community-plugins)
that pins their repository at a commit, and the catalog calls a reusable workflow here to
build and package that source the same way every time:

- check out the pinned source,
- package a `shell`/`python`/`node`/`jvm` plugin, or compile a `native` plugin for each
  declared platform,
- produce a `.bkg` (core ADR-016: manifest plus per-platform/runtime payloads with their
  hashes) and record its tree hash,
- run the plugin's `spec` and check it agrees with the manifest before publishing,
- sign the published artifact with a project-held key.

Pinning the build here, rather than in each author's repository, is what makes a
community plugin reproducible: the same descriptor and commit always produce the same
package.

## Status

Early. This repository holds the README and the model for now; the reusable build
workflow itself is tracked in the Brokoli repository and lands next. The descriptor
format it consumes lives in `brokoli-community-plugins`.
