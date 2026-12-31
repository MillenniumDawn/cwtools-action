"""Run the unit tests and say in an annotation how they went."""
import re, subprocess, sys
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], capture_output=True, text=True)
print(r.stderr)
last = r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "no output"
failed = re.findall(r"(?m)^(?:FAIL|ERROR): (\S+)", r.stderr)
why = re.findall(r"(?m)^(\w+(?:Error|Exception)[^\n]*)$", r.stderr)
text = f"{last}; {sorted(set(failed))}; {why[:4]}".replace("%", "%25").replace("\n", " ")
print(f"::notice title=Unit tests::{text[:1500]}")
sys.exit(r.returncode)
