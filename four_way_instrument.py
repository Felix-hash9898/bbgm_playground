"""Extend the existing performance taps for longer native UI requests."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
worker = root / "src/worker"
menu = worker / "api/playMenu.ts"
ui = root / "src/ui/util/toWorker.ts"
tap = worker / "util/performanceAuditTap.ts"
cache = worker / "db/Cache.ts"


def replace(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"{path} does not contain exactly one {old!r}")
    path.write_text(text.replace(old, new, 1))


actions = ("month", "untilPlayoffs", "throughPlayoffs")
replace(menu, 'await playAmount("month", conditions);',
        'await perfDay(() => playAmount("month", conditions));')
for action in actions[1:]:
    start = f"\t{action}: async (param: unknown, conditions: Conditions) => {{"
    source = menu.read_text()
    i = source.index(start) + len(start)
    end = source.index("\n\t},", i)
    menu.write_text(source[:i] + "\n\t\tawait perfDay(async () => {"
                    + source[i:end] + "\n\t\t});" + source[end:])
game_lock = 'lock.get("gameSim")' if "\n\tlock," in menu.read_text() else "sim.isActive()"
replace(menu, "const playMenu = {", """const playMenu = {
    perfTournamentPolicy: async () => {
        await league.setGameAttributes({spectator: true, stopOnInjury: false});
        await idb.cache.flush();
        return {spectator: g.get("spectator"), stopOnInjury: g.get("stopOnInjury")};
    },
    perfGameLock: async () => BENCHMARK_GAME_LOCK,""".replace("BENCHMARK_GAME_LOCK", game_lock))

ui_source = ui.read_text()
old = '(name === "day" || name === "week")'
if ui_source.count(old) != 2:
    raise ValueError("benchmark UI tap is missing")
ui.write_text(ui_source.replace(old,
    '(["day", "week", "month", "untilPlayoffs", "throughPlayoffs"].includes(String(name)))'))

with tap.open("a") as out:
    out.write("""
const transaction = IDBDatabase.prototype.transaction;
IDBDatabase.prototype.transaction = function (...args: Parameters<typeof transaction>) {
    const tx = transaction.apply(this, args);
    if (!active || args[1] !== "readwrite" || !this.name.startsWith("league")) return tx;
    const sample = active;
    const begin = performance.now();
    tx.addEventListener("complete", () => {
        const metric = sample.nativeLeagueWrite ??= {calls: 0, ms: 0};
        metric.calls += 1;
        metric.ms += performance.now() - begin;
    }, {once: true});
    return tx;
};
""")

# Official queues the native requests in a single flush, outside the captured
# loop instrumented in the Playground descendants.
source = cache.read_text()
prefix = "\t\t\tfor (const { store, deletes, dirtyRecords } of pending) {"
if prefix in source:
    end = '\n\t\t\tawait perfAsync("idbCommitWait", () => tx.done);'
    before_queue = '\t\t\ttx = db.transaction(stores, "readwrite");\n\n'
    replace(cache, before_queue + prefix,
            before_queue + '\t\t\tperfSync("idbQueue", () => {\n' + prefix)
    replace(cache, end, '\n\t\t\t});\n' + end)
