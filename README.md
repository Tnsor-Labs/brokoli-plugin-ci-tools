# brokoli-plugin-ci-tools

Reusable, pinned CI for building [Brokoli](https://github.com/Tnsor-Labs/brokoli)
community plugins from pinned source.

A plugin author never uploads a binary. They submit a descriptor to
[`brokoli-community-plugins`](https://github.com/Tnsor-Labs/brokoli-community-plugins)
that pins their repository at a commit, and the catalog calls the reusable workflow here
to build and package that source the same way every time:

- check out the pinned source,
- build the payload (a build command for compiled plugins; a copy of the source for
  interpreted `python`/`node`/`jvm` ones),
- derive the plugin's node types from its own `spec` and package a `.bkg` (core ADR-016:
  manifest plus per-platform/runtime payloads with their tree hashes), self-verifying the
  tree hash and that `spec` agrees with the manifest,
- sign the `.bkg` with the project cosign key (when configured),
- publish the `.bkg` to a GitHub Release and upsert the catalog's `index.json` (the flat
  catalog `brokoli plugins install <name> --from community` resolves against).

Pinning the build here, rather than in each author's repository, is what makes a
community plugin reproducible: the same descriptor and commit always produce the same
package.

## Reusable workflow

`.github/workflows/build-plugin.yml` is a `workflow_call` workflow. The catalog maps a
descriptor to its inputs and calls it:

```yaml
jobs:
  build:
    uses: Tnsor-Labs/brokoli-plugin-ci-tools/.github/workflows/build-plugin.yml@v1
    with:
      plugin_name:     hello-py
      plugin_version:  0.1.0
      description:     "A hello-world source"
      runtime:         python              # python | node | jvm | native
      source_repo:     your-org/brokoli-plugin-hello
      source_commit:   e3b0c44298fc1c149afbf4c8996fb92427ae41e4
      source_subdir:   .
      entrypoint:      main.py
      requires_json:   '{"python":">=3.8"}'
      brokoli_version: v0.28.0             # a release carrying `plugins package`/`plugins spec`
    secrets:
      cosign_key:      ${{ secrets.COSIGN_KEY }}
      cosign_password: ${{ secrets.COSIGN_PASSWORD }}
```

Each call builds one payload (one runtime, one platform). An interpreted plugin calls it
once with `os`/`arch` left at `any`. A compiled plugin passes `runtime: native`, concrete
`os`/`arch`, and a `build_command` that writes the built files into `$PAYLOAD_DIR`; it
calls the workflow once per target platform.

### Inputs

| Input | Required | Notes |
| --- | --- | --- |
| `plugin_name`, `plugin_version` | yes | Catalog identity (authoritative). |
| `description` | no | Shown in the catalog. |
| `runtime` | yes | `python` \| `node` \| `jvm` \| `native`. |
| `os`, `arch` | no | GOOS/GOARCH for `native`; `any` for interpreted (default). |
| `source_repo`, `source_commit` | yes | Author repo and a full 40-char commit SHA. |
| `source_subdir` | no | Payload root within the source (default `.`). |
| `entrypoint` | yes | File to run, relative to the payload root. |
| `requires_json` | no | Runtime constraints, e.g. `{"python":">=3.9"}`. |
| `build_command` | no | Compiled plugins only; runs in the source dir and writes into `$PAYLOAD_DIR`. |
| `brokoli_version` | yes | The `brokoli` release that provides `plugins package`/`plugins spec`. |
| `tools_ref` | no | Pin of this repo's scripts (default `main`). |
| `runner` | no | Runner label (default `ubuntu-latest`). |

`cosign_key`/`cosign_password` are optional secrets; without them the signing step is
skipped and the `.bkg` is published unsigned.

## Scripts

The brokoli-specific steps live in `scripts/` so they are identical in CI and runnable
locally:

- `package-plugin.sh` — given a staging directory of built payload trees, runs
  `brokoli plugins spec` to derive node types, synthesizes `manifest.json`, builds and
  self-verifies the `.bkg` (`brokoli plugins package --verify`), and upserts the index.
- `synthesize_manifest.py` — merges the plugin's `spec` output (node types, config schema)
  with the catalog identity and payload list into the staging `manifest.json`.
- `make_index.py` — upserts a built package into the catalog `index.json` (core's flat
  ADR-016 §5 format), one entry per name.

### Build one locally

With a `brokoli` binary that has `plugins package`/`plugins spec`, and the payload staged
under `<staging>/payloads/<key>`:

```bash
scripts/package-plugin.sh \
  --brokoli ./brokoli \
  --staging-dir ./staging \
  --name hello-py --version 0.1.0 --description "A hello-world source" \
  --payloads-json '[{"runtime":"python","os":"any","arch":"any","path":"payloads/py","entrypoint":"main.py","requires":{"python":">=3.8"}}]' \
  --spec-runtime python --spec-entrypoint main.py --spec-payload-path payloads/py \
  --spec-requires 'python=>=3.8' \
  --out-dir ./dist \
  --archive-url https://github.com/Tnsor-Labs/brokoli-community-plugins/releases/download/hello-py-0.1.0/hello-py-0.1.0.bkg
```

This produces `dist/hello-py-0.1.0.bkg`, its `.sha256`, and an upserted `dist/index.json`
— the same artifacts the workflow publishes.

## Current scope

- Interpreted runtimes (`python`/`node`/`jvm`) build end to end.
- `native` builds one platform per call via `build_command`; merging several platform
  payloads into a single multi-payload `.bkg` is the catalog's aggregation step and is
  being wired next.
- Signing uses a project-held cosign key supplied as a repository/org secret; provisioning
  that key is handled separately. Without it, packages publish unsigned.
