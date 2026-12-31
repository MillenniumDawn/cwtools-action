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
`cli_version` blank to use the default release. The workflow runs only on request.

- `fail_on: none` reports findings without failing the job. Choose `error` or
  `warning` to fail at that severity or higher. Setup errors, scan errors
  and errors in the rules themselves always fail.
- The run summary shows the mod, rules and engine revisions and finding counts.
  Download `cwtools-md-report` for the full JSON, even if the severity check
  failed. The artifact expires after 14 days.
- This scan uses the HOI4 rules that the VS Code extension currently uses, read
  from [`rules-pins-v2.json`](https://github.com/MillenniumDawn/cwtools-vscode/blob/main/rules-pins-v2.json),
  and no base game. The checks that need one do not run, and the log names them.
  Set `cache_release` or the variable `HOI4_CACHE_RELEASE` to turn them on, as
  described in [Check a mod against the base game](docs/base-game-cache.md). The
  mod's `cwtools.toml` is ignored.

## Choose the CLI version

The manual workflow and the example download a
[cwtools-vscode release](https://github.com/MillenniumDawn/cwtools-vscode/releases)
and choose it in this order:

1. `cli_version`, to test a release for one run.
2. The Actions repository variable `CWTOOLS_CLI_VERSION`, for long-term use.
3. The default in the workflow file, `v4.2.3`.

The release must include `SHA256SUMS` and the Linux CLI archive. Older releases
such as `v4.0.19` have only the VSIX and will not work. Use v4.2.3 or later for
HOI4: older versions misread the current rules and report errors that are not
there. Download and checksum failures stop the job.

## Use in your mod

Copy [the manual GitHub workflow](examples/GitHub_CWToolsCI.yml) into
`.github/workflows/` on your default branch. It checks out the mod and
the rules separately. For a mod in a subdirectory, change `modPath` to
`mod/your-folder`. For another game, change `game` and the rules checkout.

Use `ubuntu-latest` with `contents: read`. If your job already checks out the
rules, call the action directly:

```yaml
- name: Validate mod
  id: scan
  uses: MillenniumDawn/cwtools-action@0036ceb7600178b49c7ec515275c1729b42eb471
  with:
    cli-version: v4.2.3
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
| `rules-path` | Directory containing `.cwt` rules or a single rules file. For HOI4 this is `Config` in the rules checkout. |
| `game` | Defaults to `hoi4`. The CLI also accepts `stellaris`, `eu4` and `custom`. Coverage varies by game. The last release for `eu5`, `ck2`, `ck3`, `vic2`, `vic3` and `ir` is v4.2.2. |
| `modPath` | Mod directory inside the workspace. Defaults to the workspace root. |
| `fail-on` | `none` (default), `error`, `warning`, `info` or `hint`. Changes the exit status, not the report. Errors in the rules fail at every setting. |
| `vanilla-cache` | Base game cache (`.cwv`), so the checks that need the base game run. The action fails if the CLI cannot use it. See [how to make one](docs/base-game-cache.md). |
| `since` | Report only files changed since the merge base with this Git ref. Omit for a full scan. Fetch the relevant history first, for example with `fetch-depth: 0`. |
| `locLanguages` | Space-separated languages such as `english french`. Defaults to all available languages. |
| `config` | Explicit, trusted `cwtools.toml`. Inputs win over it, and it wins over the defaults of `game` and `fail-on`. Its `directory`, `rules` and `report-type` are not used. Without it the action passes an empty config to prevent automatic discovery. |

Relative paths start at `GITHUB_WORKSPACE`. Paths inside `cwtools.toml` start at
its directory. The action uses Bash and Python 3 with the standard library.
Release downloads also need `curl`.

`cli-version` needs a Linux runner. On macOS and Windows, download the CLI in an
earlier step and pass it as `cli-path`. A job container needs glibc, so Alpine does
not work. Git does not trust the checkout in a container, so `since` also needs a
step with `git config --global --add safe.directory '*'` there.

### Results

The action emits up to nine GitHub annotations for findings, errors first. GitHub
shows ten errors per step, so the reason for a failure still fits. The step outputs
`reported`, `errors` and `warnings` count the entire report. `report` is the
absolute path to the CLI's `json-detailed` file in the runner's temp directory.
Use `steps.scan.outputs.report` in a later step to upload it. The example checks
for a report even on failure. Incomplete scans do not publish a report output.
A scan with broken rules does. The log lists every error in the rules, because
`since` and the filters in a `config` can leave them out of the report.

Paths in the annotations and the report start at the root of the repository that
holds the mod, so they match a pull request wherever the workflow checks the mod
out. Files outside that repository, such as the rules, have absolute paths.

### Migrating from the original action

This fork is not a drop-in replacement for `cwtools/cwtools-action@v1.1.0`.

- Replace `CWToolsCLIVersion` with a Rust CLI source above. Replace `rules` and
  `rulesRef` with a pinned checkout and `rules-path`.
- Replace `changedFilesOnly` with `since`. Full scans are now the default.
- Replace `suppressedFiles` and `suppressedOffenceCategories` with `ignore-files`,
  `ignore-dirs` or `ignore-codes` in an explicit config. These filters apply
  before the severity check, not per annotation level.
- The old `cache` archives and `vanillaMode` are not supported. For base-game
  lookups use `vanilla-cache` with a file from the Rust CLI.
- Remove the Checks API token. Annotations belong to the workflow step. Use the
  `report` output instead of a fixed `output.json` in the checkout.

## Development

Run `python3 -m unittest discover -s tests -v` with Python 3.11 or newer for the
offline suite. CI also checks Ruff formatting and lint, runs actionlint and
validates two small fixtures with a released CLI, one of them with a base game
cache. It does not scan
Millennium Dawn on a push or pull request.

## Credits

Yard1 built the original [CWTools](https://github.com/cwtools/cwtools)
integration, including game and rules selection, changed-file filtering and
inline annotations. He based the action on Alberto Gimeno's
[rubocop-action](https://github.com/gimenete/rubocop-action).

This fork retains Antoni Baum's 2019 copyright notice and [MIT license](LICENSE).
