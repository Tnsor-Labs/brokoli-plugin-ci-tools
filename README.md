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
- build it a second time and compare: both packages must be the same, byte for byte,
- sign the `.bkg` with the project cosign key (when configured),
- publish the `.bkg` to a GitHub Release and upsert the catalog's `index.json` (the flat
  catalog `brokoli plugins install <name> --from community` resolves against).

Pinning the build here, rather than in each author's repository, is what makes a
community plugin reproducible: the same descriptor and commit always produce the same
package. A published version never changes. If a build of it comes out different, nothing
is published, and the descriptor needs a new version.

## What the author's code can reach

The build command and the plugin's `spec` are the author's code, and review does not read
all of it. They run in a job of their own, on a machine that has a read-only token, no
secrets and no cache. The job that publishes gets the package as a file. It checks that it
is the plugin and version the descriptor names, and runs nothing that is in it.

| Workflow | Job | Runs the author's code | Has |
| --- | --- | --- | --- |
| `package-plugin.yml` | Package | yes | a token that can read |
| `build-plugin.yml` | Publish | no | a token that can write to the catalog, the signing key |

Keep that line when you change these files. Two more rules follow from it: inputs reach a
script as environment variables, never as `${{ }}` inside the script, and actions of others
are pinned to a commit.

## Reusable workflow

`.github/workflows/build-plugin.yml` is a `workflow_call` workflow. The catalog maps a
descriptor to its inputs and calls it:

```yaml
jobs:
  build:
    uses: Tnsor-Labs/brokoli-plugin-ci-tools/.github/workflows/build-plugin.yml@<commit>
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
      tools_ref:       <commit>            # the same commit as above
      infisical_project_id: ${{ vars.INFISICAL_PROJECT_ID }}
    secrets:
      infisical_client_id:     ${{ secrets.INFISICAL_CLIENT_ID }}
      infisical_client_secret: ${{ secrets.INFISICAL_CLIENT_SECRET }}
```

The calling job needs `permissions: contents: write`.

Each call builds one package. An interpreted plugin has one payload for every platform. A
compiled plugin, or a shell script, passes `runtime: native`, the `platforms_json` to build
for and a `build_command`. The command runs once per platform, with `GOOS`, `GOARCH`,
`TARGET_OS` and `TARGET_ARCH` set, and writes the built files into `$PAYLOAD_DIR`. One of
the platforms has to be the runner's, `linux`/`amd64`, since the plugin's `spec` runs there.

For two builds to be the same, leave out what changes between them. `SOURCE_DATE_EPOCH` is
the time of the commit, and Go builds with `-trimpath`.

### Inputs

| Input | Required | Notes |
| --- | --- | --- |
| `plugin_name`, `plugin_version` | yes | Catalog identity (authoritative). |
| `description` | no | Shown in the catalog. |
| `runtime` | yes | `python` \| `node` \| `jvm` \| `native`. |
| `platforms_json` | for `native` | `[{"os":"linux","arch":"amd64"},...]` |
| `source_repo`, `source_commit` | yes | Author repo and a full 40-char commit SHA. |
| `source_subdir` | no | Payload root within the source (default `.`). |
| `entrypoint` | yes | File to run, relative to the payload root. |
| `requires_json` | no | Runtime constraints, e.g. `{"python":">=3.9"}`. |
| `build_command` | for `native` | Runs in the source dir and writes into `$PAYLOAD_DIR`. |
| `brokoli_version` | yes | The `brokoli` release that provides `plugins package`/`plugins spec`. |
| `tools_ref` | no | Pin of this repo's scripts (default `main`). |
| `runner` | no | Runner label (default `ubuntu-latest`). |

The signing key is read from Infisical with the two `infisical_client_*` secrets. Without
them the signing step is skipped and the `.bkg` is published unsigned. Once they are set,
publish the same version again to add the signature.

## Scripts

The brokoli-specific steps live in `scripts/` so they are identical in CI and runnable
locally:

- `build-plugin.sh` builds the payload(s) from a checkout and calls `package-plugin.sh`.
- `check_package.py` checks a package without running it: its name, its version, and that
  it holds plain files only.
- `publish-release.sh` and `publish-index.sh` publish it.
- `package-plugin.sh` — given a staging directory of built payload trees, runs
  `brokoli plugins spec` to derive node types, synthesizes `manifest.json`, builds and
  self-verifies the `.bkg` (`brokoli plugins package --verify`), and upserts the index.
- `synthesize_manifest.py` — merges the plugin's `spec` output (node types, config schema)
  with the catalog identity and payload list into the staging `manifest.json`.
- `make_index.py` — upserts a built package into the catalog `index.json` (core's flat
  ADR-016 §5 format), one entry per name.

### Build one locally

With a `brokoli` binary (v0.28.0 or later), and the source checked out in `./src`:

```bash
BROKOLI=$(command -v brokoli) PLUGIN_NAME=hello-py PLUGIN_VERSION=0.1.0 \
  DESCRIPTION="A hello-world source" RUNTIME=python ENTRYPOINT=main.py \
  scripts/build-plugin.sh ./src ./dist
```

This writes `dist/hello-py-0.1.0.bkg`. With the values of the descriptor, it is the same
file that the catalog publishes, so `sha256sum` shows the digest that is in `index.json`.

### Tests

```bash
python3 -m unittest discover tests
```

CI also packages a Python, a shell and a Go plugin with `package-plugin.yml`.
