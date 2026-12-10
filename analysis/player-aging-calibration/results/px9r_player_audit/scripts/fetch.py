"""Download GitHub Actions artifacts whose names match a regex into DEST/<name>/ (latest per name)."""
import io, json, os, re, subprocess, sys, zipfile

REPO = "Felix-hash9898/bbgm_playground"
pattern = re.compile(sys.argv[1])
dest = sys.argv[2]
run_id = sys.argv[3] if len(sys.argv) > 3 else None
os.makedirs(dest, exist_ok=True)

path = f"repos/{REPO}/actions/runs/{run_id}/artifacts" if run_id else f"repos/{REPO}/actions/artifacts"
out = subprocess.run(["gh", "api", path, "--paginate", "-q", ".artifacts[]|select(.expired==false)|[.id,.name,.created_at]"],
                     check=True, capture_output=True, text=True).stdout
rows = [json.loads(l) for l in out.splitlines() if l.strip()]
latest = {}
for aid, name, ts in rows:
    if pattern.search(name) and (name not in latest or ts > latest[name][1]):
        latest[name] = (aid, ts)
print(len(latest), "artifacts")
for name, (aid, _) in sorted(latest.items()):
    target = os.path.join(dest, name)
    if os.path.isdir(target) and os.listdir(target):
        continue
    raw = subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{aid}/zip"], check=True, capture_output=True).stdout
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        z.extractall(target)
    print("got", name)
