"""Run the Rust CWTools CLI and publish its detailed report to GitHub Actions."""

import hashlib
import io
import json
import os
import re
import secrets
import subprocess
import tarfile
import tempfile
from itertools import chain, islice
from pathlib import Path

RELEASES = "https://github.com/MillenniumDawn/cwtools-vscode/releases/download"
SEVERITIES = {
    "Error": "error",
    "Warning": "warning",
    "Information": "notice",
    "Hint": "notice",
}


def download(url: str) -> bytes:
    curl = ["curl", "-qfsSL", "--proto", "=https", "--max-time", "90", "--retry", "2"]
    result = subprocess.run([*curl, url], capture_output=True, check=False)
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip()
        raise ValueError(f"Cannot download {url}: {reason}")
    return result.stdout


def executable(directory: Path) -> Path:
    version, local = os.environ["CLI_VERSION"], os.environ["CLI_PATH"]
    if bool(version) == bool(local):
        raise ValueError("Set exactly one of cli-version or cli-path")
    if local:
        if not Path(local).is_absolute():
            raise ValueError("cli-path must be an absolute path to a trusted binary")
        return Path(local)

    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-pre\.[0-9]+)?", version):
        raise ValueError("cli-version must be an exact vX.Y.Z or vX.Y.Z-pre.N tag")
    arch = {"X64": "x64", "ARM64": "arm64"}.get(os.environ["RUNNER_ARCH"])
    if os.environ["RUNNER_OS"] != "Linux" or not arch:
        raise ValueError("CLI downloads require a Linux x64 or arm64 runner")
    asset = f"cwtools-linux-{arch}.tar.gz"
    url = f"{RELEASES}/{version}"
    manifest = download(f"{url}/SHA256SUMS").decode("ascii").splitlines()
    entries = [line.split() for line in manifest]
    digests = [entry[0] for entry in entries if entry[1:] == [asset]]
    if len(digests) != 1:
        raise ValueError(f"Missing or duplicate checksum for {asset}")
    archive = download(f"{url}/{asset}")
    if hashlib.sha256(archive).hexdigest() != digests[0]:
        raise ValueError(f"Mismatched checksum for {asset}")

    binary = directory / "cwtools"
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        member = tar.getmember("cwtools")
        if not member.isfile():
            raise ValueError("Expected a regular cwtools executable")
        source = tar.extractfile(member)
        if source is None:
            raise ValueError("Cannot read cwtools from release archive")
        binary.write_bytes(source.read())
    binary.chmod(0o700)
    return binary


def command(directory: Path, report: Path) -> list[str]:
    workspace = Path(os.environ["GITHUB_WORKSPACE"]).resolve()
    mod = (workspace / os.environ["MOD_PATH"]).resolve()
    if not mod.is_relative_to(workspace) or not mod.is_dir():
        raise ValueError("modPath must be a directory inside the workspace")
    if not os.environ["RULES_PATH"]:
        raise ValueError("rules-path must point to a rules directory or .cwt file")
    rules = (workspace / os.environ["RULES_PATH"]).resolve(strict=True)
    config = os.environ["CONFIG_PATH"]
    if not config:
        # Don't let the mod change the workflow's validation policy.
        config = str(directory / "empty.toml")
        Path(config).touch()
    args = [
        str(executable(directory)),
        "validate",
        "--game",
        os.environ["GAME"],
        "--directory",
        str(mod),
        "--rules",
        str(rules),
        "--config",
        str(workspace / config),
        "--fail-on",
        os.environ["FAIL_ON"],
        "--report-type",
        "json-detailed",
        "--output-file",
        str(report),
    ]
    if cache := os.environ["VANILLA_CACHE"]:
        # The CLI only warns about a file that is not there, and then skips the checks.
        cache_file = (workspace / cache).resolve(strict=True)
        args.extend(["--vanilla-cache", str(cache_file)])
    if since := os.environ["SINCE"]:
        args.extend(["--since", since])
    for language in os.environ["LOC_LANGUAGES"].split():
        args.extend(["--loc-language", language])
    return args


def escape(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def append(variable: str, text: str) -> None:
    try:
        with Path(os.environ[variable]).open("a", encoding="utf-8") as stream:
            stream.write(text)
    except OSError as exc:
        raise ValueError(f"Cannot write {variable}: {exc}") from exc


def diagnostics(report: Path) -> dict[str, list[dict]]:
    try:
        data = json.loads(report.read_bytes())
    except (OSError, ValueError) as exc:
        raise ValueError(f"Missing or unreadable CWTools report: {exc}") from exc
    if (
        not isinstance(data, dict)
        or data.get("schemaVersion") != 1
        or not isinstance(data.get("diagnostics"), list)
        or data.get("reported") != len(data["diagnostics"])
    ):
        raise ValueError("Invalid or incomplete CWTools json-detailed report")
    groups: dict[str, list[dict]] = {severity: [] for severity in SEVERITIES}
    for row in data["diagnostics"]:
        if (
            not isinstance(row, dict)
            or not all(
                isinstance(row.get(key), str)
                for key in ("severity", "file", "code", "message")
            )
            or row["severity"] not in SEVERITIES
            or any(
                type(row[key]) is not int or row[key] < 1
                for key in ("startLine", "startColumn")
                if key in row
            )
        ):
            raise ValueError("Invalid CWTools diagnostic")
        groups[row["severity"]].append(row)
    return groups


def publish(groups: dict[str, list[dict]], report: Path) -> None:
    counts = {severity: len(rows) for severity, rows in groups.items()}
    total = sum(counts.values())
    # GitHub shows ten errors per step. Prioritize errors over lower severities, and
    # leave one for the reason of a failure.
    for row in islice(chain.from_iterable(groups.values()), 9):
        file = escape(row["file"]).replace(":", "%3A").replace(",", "%2C")
        location = f"file={file}"
        if "startLine" in row:
            location += f",line={row['startLine']}"
            if "startColumn" in row:
                location += f",col={row['startColumn']}"
        # Syntax errors in the mod have no code.
        message = escape(": ".join(filter(None, (row["code"], row["message"]))))
        print(f"::{SEVERITIES[row['severity']]} {location}::{message}")

    append(
        "GITHUB_STEP_SUMMARY",
        f"## CWTools: {total} findings\n\n"
        + "".join(f"* {level}: {counts[level]}\n" for level in SEVERITIES),
    )
    append(
        "GITHUB_OUTPUT",
        f"reported={total}\nerrors={counts['Error']}\n"
        f"warnings={counts['Warning']}\nreport={report}\n",
    )


def failure(status: int, log: str) -> str:
    """Say in the CLI's own words why a scan did not finish."""
    lines = [line.strip() for line in log.splitlines()]
    errors = [line for line in lines if line.startswith("error: ")]
    # A few messages have no prefix, and a crash ends with a note on backtraces.
    others = [line for line in lines if line and not line.startswith("note: ")]
    reason = "\n".join(line.removeprefix("error: ") for line in errors or others[-1:])
    return f"cwtools failed with exit code {status}: {reason}"


def check_vanilla_cache(log: str) -> None:
    """Reject a skipped cache even when a live game supplies the missing data."""
    warnings = [
        line.strip().removeprefix("warn: ")
        for line in log.splitlines()
        if line.strip().startswith("warn: ") and "vanilla cache" in line
    ]
    # The CLI logs the load before checking the mod's replace_path rules.
    if (
        not re.search(r"(?m)^ *Loaded \d+ base-game instances.* from cache ", log)
        or "no base-game data loaded" in log
        or any("using a live base-game index" in warning for warning in warnings)
    ):
        reason = warnings[0] if warnings else "CLI did not confirm cache use"
        raise ValueError(f"The base game cache was not used: {reason}")
    for warning in warnings:
        print(f"::warning::{escape(warning)}")


def main() -> int:
    directory = Path(tempfile.mkdtemp(prefix="cwtools-", dir=os.environ["RUNNER_TEMP"]))
    report = directory / "report.json"
    args = command(directory, report)
    # CLI logs can contain untrusted mod text, including workflow commands.
    token = secrets.token_hex(24)
    print(f"::stop-commands::{token}", flush=True)
    try:
        result = subprocess.run(
            args,
            env={**os.environ, "XDG_CACHE_HOME": str(directory / "cache")},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        print(result.stdout, end="")
    finally:
        print(f"\n::{token}::", flush=True)
    if result.returncode not in (0, 1):
        print(f"::error::{escape(failure(result.returncode, result.stdout))}")
        return result.returncode
    if os.environ["VANILLA_CACHE"]:
        check_vanilla_cache(result.stdout)
    groups = diagnostics(report)
    publish(groups, report)
    # The CLI keeps going with the rules it could load, so "fail-on: none" would
    # pass on a scan that skipped part of the mod.
    broken = [row for row in groups["Error"] if row["code"].startswith("CW60")]
    if broken:
        first = f"{broken[0]['file']}: {broken[0]['message']}"
        raise ValueError(f"Errors in the rules: {len(broken)}. First: {first}")
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, tarfile.TarError) as error:
        print(f"::error::{escape(str(error))}")
        raise SystemExit(2) from error
