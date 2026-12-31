"""Download the v4.2.3 CLI for this runner. Off Linux the action gets it as cli-path."""
import io, os, platform, subprocess, sys, tarfile, zipfile
from pathlib import Path
asset = sys.argv[1]
name = asset or f"cwtools-linux-{'arm64' if platform.machine() in ('aarch64', 'arm64') else 'x64'}.tar.gz"
url = f"https://github.com/MillenniumDawn/cwtools-vscode/releases/download/{os.environ['CLI']}/{name}"
data = subprocess.run(["curl", "-fsSL", "--retry", "3", url], check=True, capture_output=True).stdout
target = Path(os.environ["RUNNER_TEMP"]) / "cli"
target.mkdir()
if name.endswith(".zip"):
    zipfile.ZipFile(io.BytesIO(data)).extractall(target)
else:
    tarfile.open(fileobj=io.BytesIO(data)).extractall(target)
binary = next(p for p in target.rglob("cwtools*") if p.is_file() and p.suffix in ("", ".exe"))
with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
    env.write(f"CLI_FILE={binary}\n")
    if asset:
        env.write(f"LOCAL={binary}\n")
version = subprocess.run([str(binary), "--version"], capture_output=True, text=True).stdout.strip()
print(f"::notice title=CLI::{binary} {version}, Python {platform.python_version()} on {platform.platform()}")
