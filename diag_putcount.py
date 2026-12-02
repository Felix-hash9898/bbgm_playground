"""Diagnostic counters (never shipped): who makes players dirty, and how many
journaled players turn out unchanged. Run AFTER instrument.py (it rewrites the tap).

usage: diag_putcount.py <root>

Adds worker stages (calls only):
  put:<file>:<line> / putAll:<file>:<line>  player cache writes by call site
  journal.unchanged / journal.sparse / journal.reset / journal.full  per flushed player
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
worker = root / "src/worker"
tap = worker / "util/performanceAuditTap.ts"
with tap.open("a") as f:
    f.write("""
(globalThis as any).__perfCount = <T>(label: string, value: T): T => {
    perfCount(label, 1);
    return value;
};
""")

sites = 0
for path in sorted(worker.rglob("*.ts")):
    if ".test." in path.name or path.name == "performanceAuditTap.ts":
        continue
    text = path.read_text()
    if "idb.cache.players.put" not in text:
        continue
    rel = path.relative_to(worker).as_posix()
    out = []
    for number, line in enumerate(text.split("\n"), 1):
        def repl(m):
            global sites
            sites += 1
            return f'(globalThis as any).__perfCount("{m.group(1)}:{rel}:{number}", idb.cache.players).{m.group(1)}('
        out.append(re.sub(r"idb\.cache\.players\.(putAll|put)\(", repl, line))
    path.write_text("\n".join(out))

cache = worker / "db/Cache.ts"
text = cache.read_text()
old = """								const change = diffPlayerForJournal(before.value, record);
								if (!change) {
									continue;
								}"""
if text.count(old) != 1:
    raise ValueError("journal diff anchor missing")
text = text.replace(old, """								const change = diffPlayerForJournal(before.value, record);
								(globalThis as any).__perfCount(!change ? "journal.unchanged" : "reset" in change ? "journal.reset" : "journal.sparse", 0);
								if (!change) {
									continue;
								}""")
old = """							} else {
								journal.changes.push({pid: id as number, reset: true});
							}"""
if text.count(old) != 1:
    raise ValueError("journal full anchor missing")
text = text.replace(old, """							} else {
								(globalThis as any).__perfCount("journal.full", 0);
								journal.changes.push({pid: id as number, reset: true});
							}""")
cache.write_text(text)
print(f"diagnostic put counters at {sites} call sites")
