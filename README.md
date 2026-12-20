# CWTools Action

Antoni Baum ([Yard1](https://github.com/Yard1)) created the
[original CWTools Action](https://github.com/cwtools/cwtools-action) to validate
Paradox mods and show findings directly on GitHub pull requests.

This Millennium Dawn fork uses the [Rust CLI](https://github.com/MillenniumDawn/cwtools-vscode/tree/main/engine)
in place of the original .NET CLI. It reports findings by default and needs no
Docker image, Ruby, bot account or write token.

## Run against Millennium Dawn

In this repository, select **Actions > Validate Millennium Dawn > Run workflow**.
Choose a Millennium Dawn branch, tag or commit (`main` by default). Leave
`cli_version` blank to use the default package. The workflow runs only on request.

- `fail_on: none` reports findings without failing the job. Choose `error` or
  `warning` to fail at that severity or higher. Setup and scan errors always fail.
- The run summary shows the mod, rules and engine revisions and finding counts.
  Download `cwtools-md-report` for the full JSON, even if the severity check
  failed. The artifact expires after 14 days.
- This scan uses pinned HOI4 rules and no base game. CW113, CW222 and CW500
  do not run without base-game data. The mod's `cwtools.toml` is ignored.

## Reuse a CLI build

The manual workflow and the example choose the CLI in this order:

1. Set `cli_version` to test a specific release for one run.
2. For long-term use, set the Actions repository variable `CWTOOLS_CLI_VERSION`
   to an exact [cwtools-vscode release tag](https://github.com/MillenniumDawn/cwtools-vscode/releases).
   The release must include `SHA256SUMS` and the Linux CLI archive. A VSIX-only
   release such as `v4.0.19` will not work. Release runs never invoke Cargo.
   Download and checksum failures stop the job.
3. With neither set, the first run compiles the pinned Rust revision, packages
   it with its license and caches the archive and checksum. Later runs in the
   same cache scope skip both the engine checkout and compilation. A new engine
   commit, platform, package format or an evicted cache requires a fresh build.

For local testing, download `cwtools-linux-x64-<engine commit>` from a trusted
**CI** run. GitHub keeps this test artifact for up to 90 days, independently of
its cache. Unzip it, then run these commands inside the extracted directory:

```sh
sha256sum --check SHA256SUMS
tar -xzf cwtools-linux-x64.tar.gz
./cwtools validate --help
```

Keep the extracted `cwtools` binary to run it again without compiling.

## Use in your mod

Copy [the manual GitHub workflow](examples/GitHub_CWToolsCI.yml) into
`.github/workflows/` on your default branch. It checks out the mod, rules and
validator separately. For a mod in a subdirectory, change `modPath` to
`mod/your-folder`. For another game, change `game` and the rules checkout.

Use `ubuntu-latest` with `contents: read`. If your job already has a trusted
executable and rules, call the action directly:

```yaml
- name: Validate mod
  id: scan
  uses: MillenniumDawn/cwtools-action@a29168a93d8e3a3b2d306aa0b39808e0408e6d52
  with:
    cli-path: ${{ runner.temp }}/bin/cwtools
    modPath: mod
    rules-path: rules/Config
    fail-on: error
```

### Inputs

Set `rules-path` and exactly one of `cli-path` or `cli-version`.

| Input | Meaning |
| --- | --- |
| `cli-path` | Absolute path to a trusted Rust `cwtools` binary. Never run a binary from an untrusted mod checkout. |
| `cli-version` | Exact `vX.Y.Z` or `vX.Y.Z-pre.N` tag. Verifies the Linux x64 or arm64 archive against the release's `SHA256SUMS`. |
| `rules-path` | Directory containing `.cwt` rules or a single rules file. For HOI4 use `Config`, not the checkout root. |
| `game` | Defaults to `hoi4`. The CLI also accepts `stellaris`, `eu4`, `eu5`, `ck2`, `ck3`, `vic2`, `vic3`, `ir` and `custom`. Coverage varies by game. |
| `modPath` | Mod directory inside the workspace. Defaults to the workspace root. |
| `fail-on` | `none` (default), `error`, `warning`, `info` or `hint`. Changes the exit status, not the report. |
| `since` | Report only files changed since the merge base with this Git ref. Omit for a full scan. Fetch the relevant history first, for example with `fetch-depth: 0`. |
| `locLanguages` | Space-separated languages such as `english french`. Defaults to all available languages. |
| `config` | Explicit, trusted `cwtools.toml`. Without it the action passes an empty config to prevent automatic discovery. |

Relative paths start at `GITHUB_WORKSPACE`. Paths inside `cwtools.toml` start at
its directory. The action uses Bash and Python 3 with the standard library.
Release downloads also need `curl`. Only source builds need Cargo.

### Results

The action emits up to ten GitHub annotations, errors first. The step outputs
`reported`, `errors` and `warnings` count the entire report. `report` is the
absolute path to the CLI's `json-detailed` file in the runner's temp directory.
Use `steps.scan.outputs.report` in a later step to upload it. The example checks
for a report even on failure. Incomplete scans do not publish a report output.

### Migrating from the original action

This fork is not a drop-in replacement for `cwtools/cwtools-action@v1.1.0`.

- Replace `CWToolsCLIVersion` with a Rust CLI source above. Replace `rules` and
  `rulesRef` with a pinned checkout and `rules-path`.
- Replace `changedFilesOnly` with `since`. Full scans are now the default.
- Replace `suppressedFiles` and `suppressedOffenceCategories` with `ignore-files`,
  `ignore-dirs` or `ignore-codes` in an explicit config. These filters apply
  before the severity check, not per annotation level.
- The old `cache` archives and `vanillaMode` are not supported. For base-game
  lookups use `vanilla` or a Rust `vanilla-cache` in the config.
- Remove the Checks API token. Annotations belong to the workflow step. Use the
  `report` output instead of a fixed `output.json` in the checkout.

## Development

Run `python3 -m unittest discover -s tests -v` with Python 3.11 or newer for the
offline suite. CI also checks Ruff formatting and lint, runs actionlint and
validates a small Stellaris fixture with the unpacked CLI before uploading the
package. It does not scan Millennium Dawn on a push or pull request.

## Credits

Yard1 built the original [CWTools](https://github.com/cwtools/cwtools)
integration, including game and rules selection, changed-file filtering and
inline annotations. He based the action on Alberto Gimeno's
[rubocop-action](https://github.com/gimenete/rubocop-action).

This fork retains Antoni Baum's 2019 copyright notice and [MIT license](LICENSE).
