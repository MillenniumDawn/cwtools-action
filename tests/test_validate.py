"""Offline contract tests for the action and the standalone release format."""

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

import validate


class ActionTests(unittest.TestCase):
    cache_loaded = (
        "  Loaded 1 base-game instances, 0 loc languages, 1 files from cache base.cwv\n"
    )

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workspace = root / "checkout"
        self.mod = self.workspace / "my mod"
        self.mod.mkdir(parents=True)
        self.rules = self.workspace / "rules" / "Config"
        self.rules.mkdir(parents=True)
        self.summary = root / "summary"
        self.output = root / "output"
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(
            patch.dict(
                os.environ,
                GITHUB_WORKSPACE=str(self.workspace),
                GITHUB_OUTPUT=str(self.output),
                GITHUB_STEP_SUMMARY=str(self.summary),
                RUNNER_TEMP=str(root),
                RUNNER_ARCH="X64",
                RUNNER_OS="Linux",
                CLI_PATH="/trusted path/cwtools",
                CLI_VERSION="",
                MOD_PATH="my mod",
                RULES_PATH="rules/Config",
                GAME="",
                FAIL_ON="",
                CONFIG_PATH="",
                VANILLA_CACHE="",
                SINCE="",
                LOC_LANGUAGES="",
            )
        )

    def simulate(self, status, report, log=""):
        def cli(args, **kwargs):
            path = Path(args[args.index("--output-file") + 1])
            self.assertFalse(path.is_relative_to(self.workspace))
            self.assertFalse(path.exists())
            if report is not None:
                path.write_text(json.dumps(report))
            return subprocess.CompletedProcess(args, status, stdout=log)

        with patch("validate.subprocess.run", side_effect=cli) as run:
            self.assertEqual(validate.main(), status)
        return run.call_args.args[0]

    def test_default_policy_ignores_mod_config_and_preserves_paths(self):
        (self.mod / "cwtools.toml").write_text("allow-empty = true")
        args = self.simulate(0, {"schemaVersion": 1, "reported": 0, "diagnostics": []})
        self.assertEqual(
            args[:4], ["/trusted path/cwtools", "validate", "--game", "hoi4"]
        )
        self.assertEqual(
            args[4:8], ["--directory", str(self.mod), "--rules", str(self.rules)]
        )
        self.assertEqual(Path(args[args.index("--config") + 1]).read_text(), "")
        self.assertEqual(
            args[10:14], ["--fail-on", "none", "--report-type", "json-detailed"]
        )
        self.assertNotIn("--since", args)
        self.assertIn("reported=0\n", self.output.read_text())
        self.assertIn("Error: 0", self.summary.read_text())

    def test_gate_failure_preserves_report_and_escapes_annotations(self):
        os.environ.update(
            FAIL_ON="error", SINCE="origin/main", LOC_LANGUAGES="english french"
        )
        row = {
            "severity": "Warning",
            "code": "CW100",
            "file": "mod/a.txt",
            "message": "x",
        }
        error = dict(
            row,
            severity="Error",
            file="a,:\n.txt",
            message="100%\r\n::error::oops",
            startLine=42,
            startColumn=5,
        )
        report = {
            "schemaVersion": 1,
            "reported": 13,
            "diagnostics": [row] * 12 + [error],
        }
        args = self.simulate(1, report)
        self.assertEqual(args[args.index("--fail-on") + 1], "error")
        self.assertEqual(
            args[-6:],
            [
                "--since",
                "origin/main",
                "--loc-language",
                "english",
                "--loc-language",
                "french",
            ],
        )
        outputs = dict(
            line.split("=", 1) for line in self.output.read_text().splitlines()
        )
        self.assertEqual(json.loads(Path(outputs.pop("report")).read_bytes()), report)
        self.assertEqual(outputs, {"reported": "13", "errors": "1", "warnings": "12"})
        log = self.log.getvalue()
        self.assertIn(
            "::error file=a%2C%3A%0A.txt,line=42,col=5::CW100: 100%25%0D%0A::error::oops",
            log,
        )
        self.assertEqual(log.count("::warning file=mod/a.txt::"), 9)
        self.assertNotIn("\n::error::oops", log)

    def test_broken_rules_fail_a_report_only_run_but_keep_the_report(self):
        row = {
            "severity": "Error",
            "code": "CW604",
            "file": "rules/Config/bad.cwt",
            "message": "unclosed clause",
        }
        report = {"schemaVersion": 1, "reported": 1, "diagnostics": [row]}
        with self.assertRaisesRegex(ValueError, r"bad\.cwt: unclosed clause"):
            self.simulate(0, report)
        self.assertIn("errors=1\n", self.output.read_text())

    def test_finding_without_a_code_is_annotated_with_its_message_only(self):
        row = {"severity": "Error", "code": "", "file": "a.txt", "message": "unclosed"}
        self.simulate(0, {"schemaVersion": 1, "reported": 1, "diagnostics": [row]})
        self.assertIn("::error file=a.txt::unclosed\n", self.log.getvalue())

    def test_incomplete_scan_does_not_publish_partial_data(self):
        for status in (2, 3, 4):
            with self.subTest(status=status):
                self.simulate(
                    status, {"schemaVersion": 1, "reported": 0, "diagnostics": []}
                )
                self.assertFalse(self.output.exists())
                self.assertFalse(self.summary.exists())

    def test_missing_or_inconsistent_report_is_not_success(self):
        for report in (
            None,
            {"schemaVersion": 2, "reported": 0, "diagnostics": []},
            {"schemaVersion": 1, "reported": 1, "diagnostics": []},
            {"schemaVersion": 1, "reported": 1, "diagnostics": [{"severity": "Other"}]},
        ):
            with self.subTest(report=report), self.assertRaises(ValueError):
                self.simulate(0, report)
            self.assertFalse(self.output.exists())

    def test_explicit_config_is_resolved_from_workspace_and_must_exist(self):
        os.environ["CONFIG_PATH"] = "policy/cwtools.toml"
        with self.assertRaises(FileNotFoundError):
            validate.main()
        config = self.workspace / "policy/cwtools.toml"
        config.parent.mkdir()
        config.touch()
        args = self.simulate(0, {"schemaVersion": 1, "reported": 0, "diagnostics": []})
        self.assertEqual(args[args.index("--config") + 1], str(config))

    def test_config_wins_over_the_defaults_and_inputs_win_over_the_config(self):
        os.environ["CONFIG_PATH"] = "cwtools.toml"
        config = self.workspace / "cwtools.toml"
        report = {"schemaVersion": 1, "reported": 0, "diagnostics": []}

        config.write_text('\ufefffail-on = "error"\n  game="stellaris"\n', "utf-8")
        args = self.simulate(1, report)
        self.assertNotIn("--fail-on", args)
        self.assertNotIn("--game", args)

        os.environ.update(GAME="eu4", FAIL_ON="none")
        args = self.simulate(0, report)
        self.assertEqual(args[args.index("--fail-on") + 1], "none")
        self.assertEqual(args[args.index("--game") + 1], "eu4")

        os.environ.update(GAME="", FAIL_ON="")
        config.write_text('# fail-on = "error"\nmin-severity = "info"\n')
        args = self.simulate(0, report)
        self.assertEqual(args[args.index("--fail-on") + 1], "none")
        self.assertEqual(args[args.index("--game") + 1], "hoi4")

    def test_vanilla_cache_is_passed_and_must_exist(self):
        os.environ["VANILLA_CACHE"] = "base.cwv"
        with self.assertRaises(FileNotFoundError):
            validate.main()
        cache = self.workspace / "base.cwv"
        cache.touch()
        report = {"schemaVersion": 1, "reported": 0, "diagnostics": []}
        args = self.simulate(0, report, self.cache_loaded)
        self.assertEqual(args[args.index("--vanilla-cache") + 1], str(cache.resolve()))

    def test_ignored_vanilla_cache_fails_with_the_reason(self):
        os.environ["VANILLA_CACHE"] = "base.cwv"
        (self.workspace / "base.cwv").touch()
        log = (
            "  warn: could not load vanilla cache base.cwv: version 19 unsupported\n"
            "  note: no base-game data loaded, so CW113 report nothing\n"
        )
        report = {"schemaVersion": 1, "reported": 0, "diagnostics": []}
        with self.assertRaisesRegex(ValueError, "not used: .*version 19 unsupported"):
            self.simulate(0, report, log)
        self.assertFalse(self.output.exists())

    def test_vanilla_cache_must_be_used_even_with_a_live_game(self):
        os.environ.update(VANILLA_CACHE="base.cwv", CONFIG_PATH="cwtools.toml")
        (self.workspace / "base.cwv").touch()
        (self.workspace / "cwtools.toml").write_text('vanilla = "game"')
        report = {"schemaVersion": 1, "reported": 0, "diagnostics": []}
        for log in (
            (
                f"{self.cache_loaded}warn: vanilla cache base.cwv does not carry "
                "this mod's replace_path view; using a live base-game index for this run\n"
            ),
            "warn: could not load vanilla cache base.cwv: bad format\n",
            self.cache_loaded + "  note: no base-game data loaded\n",
            "",
        ):
            with self.subTest(log=log), self.assertRaisesRegex(ValueError, "not used"):
                self.simulate(0, report, log)
            self.assertFalse(self.output.exists())

    def test_outdated_vanilla_cache_is_used_with_a_warning(self):
        os.environ["VANILLA_CACHE"] = "base.cwv"
        (self.workspace / "base.cwv").touch()
        report = {"schemaVersion": 1, "reported": 0, "diagnostics": []}
        warning = "vanilla cache base.cwv was built with other rules"
        self.simulate(0, report, self.cache_loaded + f"warn: {warning}\n")
        self.assertIn(f"::warning::{warning}", self.log.getvalue())

    def test_symlink_outside_workspace_is_not_a_mod(self):
        (self.workspace / "outside").symlink_to(self.workspace.parent)
        os.environ["MOD_PATH"] = "outside"
        with self.assertRaisesRegex(ValueError, "modPath"):
            validate.main()

    def test_choose_one_trusted_cli_source(self):
        for path, version in (
            ("", ""),
            ("relative", ""),
            ("/bin/other", "v1.0.0"),
            ("", "../main"),
        ):
            with (
                self.subTest(path=path, version=version),
                self.assertRaises(ValueError),
            ):
                os.environ.update(CLI_PATH=path, CLI_VERSION=version)
                validate.executable(self.workspace)

    @patch("validate.download")
    def test_release_uses_only_the_matching_verified_executable(self, download):
        os.environ.update(CLI_VERSION="v4.1.42-pre.1", CLI_PATH="", RUNNER_ARCH="ARM64")
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            for name in ("cwtools", "../unexpected"):
                member = tarfile.TarInfo(name)
                member.size = 3
                tar.addfile(member, io.BytesIO(b"cli"))
        payload = archive.getvalue()
        digest = hashlib.sha256(payload).hexdigest()
        asset = "cwtools-linux-arm64.tar.gz"
        download.side_effect = [f"{digest}  {asset}\n".encode(), payload]
        binary = validate.executable(self.workspace)
        url = "https://github.com/MillenniumDawn/cwtools-vscode/releases/download/v4.1.42-pre.1"
        self.assertEqual(
            download.call_args_list, [call(f"{url}/SHA256SUMS"), call(f"{url}/{asset}")]
        )
        self.assertEqual(binary.read_bytes(), b"cli")
        self.assertTrue(os.access(binary, os.X_OK))
        self.assertFalse((self.workspace.parent / "unexpected").exists())

    @patch("validate.download")
    def test_bad_checksums_fail_before_unpacking(self, download):
        os.environ.update(CLI_VERSION="v4.0.20", CLI_PATH="")
        digest = hashlib.sha256(b"bad").hexdigest()
        line = f"{digest}  cwtools-linux-x64.tar.gz\n"
        for manifest in (
            line.replace("x64", "arm64"),
            line * 2,
            line.replace(digest, "0" * 64),
        ):
            download.side_effect = [manifest.encode(), b"bad"]
            with (
                self.subTest(manifest=manifest),
                self.assertRaisesRegex(ValueError, "checksum"),
            ):
                validate.executable(self.workspace)
            self.assertFalse((self.workspace / "cwtools").exists())
