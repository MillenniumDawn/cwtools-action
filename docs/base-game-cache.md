# Check a mod against the base game

A GitHub runner has no Hearts of Iron IV, so by default the action cannot tell a
missing sprite, idea or event from one that the base game defines. It skips those
checks (CW113, CW222, CW500 and newer ones that need the base game).

A base game cache turns them on. It is one `.cwv` file, made once on a PC that
has the game, uploaded to a GitHub release, and downloaded by each run. The
`.cwb` files that CWTools also writes hold one parsed script each and are not
used here.

## Make a new file when something changes

| Change | What happens with the old file |
| --- | --- |
| New CWTools CLI version | It is refused if the cache format changed. The run fails and says so. A file made with v4.2.0 does not work with any later release, so make a new one when you update. |
| `replace_path` added to or removed from the mod's `descriptor.mod` | It is refused. The run fails and says so. |
| Game patch | It is still used, and new base game names are reported as missing. **Nothing warns you.** |
| New rules | It is still used, and some names may be missing. Versions after v4.2.0 show a warning. |

A file belongs to one mod, because it leaves out the base game files that the
mod's `replace_path` lines hide.

## 1. Make the file

You need the game installed and up to date, a checkout of the mod, a checkout of
the rules, and the CLI from the
[cwtools-vscode release](https://github.com/MillenniumDawn/cwtools-vscode/releases)
that your workflow uses. Any system works: the file is the same format on all of
them. Use the rules commit under `hoi4` in
[`rules-pins-v2.json`](https://github.com/MillenniumDawn/cwtools-vscode/blob/main/rules-pins-v2.json).

In PowerShell, from the folder that holds `cwtools.exe`:

```powershell
$game  = "C:\Program Files (x86)\Steam\steamapps\common\Hearts of Iron IV"
$mod   = "C:\Millennium-Dawn"
$rules = "C:\cwtools-hoi4-config\Config"

.\cwtools.exe cache-vanilla --game hoi4 --vanilla $game --rules $rules --output base-game.cwv
.\cwtools.exe validate --game hoi4 --directory $mod --rules $rules --vanilla $game --vanilla-cache base-game.cwv --fail-on none
```

The second command fits the file to the mod. It must print `Rebuilt vanilla
cache` if the mod has `replace_path` lines. Versions after v4.2.0 can do both in
one step:

```powershell
.\cwtools.exe cache-vanilla --game hoi4 --vanilla $game --rules $rules --directory $mod --output base-game.cwv
```

Then check the file without the game:

```powershell
.\cwtools.exe validate --game hoi4 --directory $mod --rules $rules --vanilla-cache base-game.cwv --fail-on none
```

The output must contain `Loaded ... base-game instances` and must not contain
`no base-game data loaded`.

## 2. Upload it to a release

Name the release after the game and CLI versions, so that an old workflow run
still finds the file it was made for:

```bash
gh release create hoi4-1.20.2-cli-4.2.0 base-game.cwv \
  --repo OWNER/REPO --prerelease \
  --title "Base game cache: HOI4 1.20.2, CLI v4.2.0" \
  --notes "Used by the validation workflow. Not a mod release."
```

`--prerelease` keeps it from becoming the repository's latest release. On the
website: **Releases > Draft a new release**, attach the file, tick **Set as a
pre-release**.

**What the file contains.** Names of base game items, variables and localisation
keys, file paths and line numbers. It has no script bodies, no localisation text
and no images. It also stores the folder the game was installed in, so on Linux
or macOS a path such as `/home/yourname/...` is readable in it. Move or
bind-mount the game to a neutral path first if that matters.

## 3. Use it in a workflow

In **this repository**, set the Actions variable `HOI4_CACHE_RELEASE` to the
release tag, or type the tag into `cache_release` for a single run. The file must
be attached as `base-game.cwv`.

In **your own workflow**, download the file and pass it on:

```yaml
- name: Download the base game cache
  run: >-
    curl -fsSL --retry 2 -o base-game.cwv
    https://github.com/OWNER/REPO/releases/download/hoi4-1.20.2-cli-4.2.0/base-game.cwv
- name: Validate
  uses: MillenniumDawn/cwtools-action@<commit>
  with:
    cli-version: v4.2.0
    modPath: mod
    rules-path: rules/Config
    vanilla-cache: base-game.cwv
```

If the cache cannot be used, the action fails at every `fail-on` setting instead
of passing with the checks turned off. A `vanilla-cache` set only in a
`cwtools.toml` does not get this check.

## Why a release and not the GitHub Actions cache

| | Release file | Actions cache |
| --- | --- | --- |
| Can you upload from a PC | Yes | No, only a workflow can write it, and a runner has no game to build it from |
| Expiry | None | Removed after 7 days without use, or earlier when the repository passes 10 GB |
| Pull requests from forks | Work, a public release needs no token | Can read caches of the base branch |
| After a game patch | Upload a new release and change one variable | Still needs the new file from somewhere |

An Actions cache in front of the release would only save a download of a few
seconds. A workflow artifact expires, a file committed to Git stays in the
history forever, and a private repository needs a token that pull requests from
forks do not get.
