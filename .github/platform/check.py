"""Compare what the action steps did with what they did on the development machine."""
import hashlib, json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
EXPECTED = {
    # small mods
    "plain": ("success", "1/0/0"), "gate": ("failure", "1/0/0"), "broken": ("failure", "0/0/0"),
    "own": ("success", "1/0/0"), "game": ("failure", "//"), "release": ("failure", "//"),
    "fitted": ("success", "1/1/0"), "unfitted": ("failure", "//"), "empty": ("failure", "//"),
    # Millennium Dawn
    "mdfull": ("success", "12318/331/6901", "e60d1571374b6512"),
    "mdgate": ("failure", "12318/331/6901", "e60d1571374b6512"),
    "mdsince": ("success", "5/0/5", "da3204e045e003da"),
    "mdbroken": ("failure", "5/0/5", "da3204e045e003da"),
    "mdcached": ("failure", "53481/40312/7998", "5ec303404db920e2"),
}
def digest(path):
    data = json.load(open(path, encoding="utf-8"))
    rows = sorted(json.dumps([d["file"], d.get("startLine"), d.get("startColumn"), d["severity"], d["code"], d["message"]]) for d in data["diagnostics"])
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16], data
steps = json.loads(os.environ["STEPS"])
bad = 0
lines = []
for name, want in EXPECTED.items():
    if name not in steps:
        continue
    step = steps[name]; out = step.get("outputs", {})
    got = [step["outcome"], "/".join(out.get(k, "") for k in ("reported", "errors", "warnings"))]
    extra = ""
    if out.get("report"):
        value, data = digest(out["report"])
        if len(want) == 3: got.append(value)
        if data["diagnostics"]: extra = f" first={data['diagnostics'][0]['file']}"
        if name == "own" and data["diagnostics"][0]["file"] != "mod/events/smoke.txt": bad += 1; extra += " WRONG PATH"
        extra += f" root={data['root']}"
    ok = tuple(got) == want
    bad += not ok
    lines.append(f"{'ok' if ok else 'WRONG'} {name} {' '.join(got)}{'' if ok else ' expected ' + ' '.join(want)}{extra}")
text = "\n".join(lines); print(text)
print(f"::{'error' if bad else 'notice'} title=Outcomes::" + text.replace("%", "%25").replace("\n", "%0A"))
sys.exit(bool(bad))
