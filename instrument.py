"""Install benchmark-only observations into a scratch production build."""
from pathlib import Path
import re
import sys


def only(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f"{path}: expected one instance of {before!r}")
    path.write_text(source.replace(before, after))


def insert_import(path, names, location):
    path.write_text(f'import {{ {names} }} from "{location}";\n' + path.read_text())


def timed_call(path, expression, label, required=False):
    source = path.read_text()
    if expression not in source:
        if required:
            raise ValueError(f"{path}: missing {label}")
        return False
    path.write_text(source.replace(expression, f'await perfAsync("{label}", () => {expression.removeprefix("await ")})'))
    return True


root = Path(sys.argv[1])
scenario = sys.argv[2] if len(sys.argv) > 2 else None
worker = root / "src/worker"
tap = worker / "util/performanceAuditTap.ts"
tap.write_text('''
type Sample = Record<string, {ms: number; calls: number}>;
let active: Sample | undefined;
let draws = 0;
const originalRandom = Math.random;
function seedRandom(seed: number) {
    let state = seed | 0;
    return () => {
        draws++;
        state = (state + 0x6d2b79f5) | 0;
        let n = Math.imul(state ^ (state >>> 15), state | 1);
        n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
        return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
    };
}
// Identical deterministic import streams for each fresh browser context.
Math.random = seedRandom(395778);
function record(label: string, elapsed: number) {
    if (!active) return;
    const value = active[label] ??= {ms: 0, calls: 0};
    value.ms += elapsed;
    value.calls++;
}
export function perfCount(label: string, count: number) {
    if (!active) return;
    const value = active[label] ??= {ms: 0, calls: 0};
    value.calls += count;
}
export function perfSync<T>(label: string, run: () => T): T {
    if (!active) return run();
    const start = performance.now();
    try { return run(); } finally { record(label, performance.now() - start); }
}
export async function perfAsync<T>(label: string, run: () => T | Promise<T>): Promise<T> {
    if (!active) return await run();
    const start = performance.now();
    try { return await run(); } finally { record(label, performance.now() - start); }
}
export async function perfDay<T>(run: () => Promise<T>): Promise<T> {
    if (active) return await run();
    active = {};
    const randomBefore = Math.random;
    draws = 0;
    Math.random = seedRandom(20261129);
    const begin = performance.now();
    let success = false;
    try {
        const result = await run();
        success = true;
        return result;
    } finally {
        const event = {workerMs: performance.now() - begin, stages: active, draws, success};
        active = undefined;
        Math.random = randomBefore ?? originalRandom;
        void fetch(new URL("/__perf/event", self.location.href), {
            method: "POST", body: JSON.stringify(event),
        }).catch(() => {});
    }
}
''')
menu = worker / "api/playMenu.ts"
insert_import(menu, "perfDay", "../util/performanceAuditTap.ts")
only(menu, 'await playAmount("day", conditions);', 'await perfDay(() => playAmount("day", conditions));')
if scenario == "k-active":
    insert_import(menu, "default as prepareBasketballOffenseForSeason", "../core/game/prepareBasketballOffense.ts")
    only(menu, "const playMenu = {", '''const playMenu = {
    perfPrepare: async () => {
        await prepareBasketballOffenseForSeason();
        await idb.cache.flush();
        const season = g.get("season");
        return (await idb.cache.players.getAll())
            .filter(p => p.tid >= 0 && p.basketballOffense?.season === season).length;
    },''')

play = worker / "core/game/play.ts"
insert_import(play, "perfAsync, perfSync", "../../util/performanceAuditTap.ts")
source = play.read_text()
source, matches = re.subn(r"return (new GameSim\(\{[\s\S]*?\}\)\.run\(\));",
                          r'return perfSync("GameSim", () => \1);', source)
if matches != 1:
    raise ValueError(f"{play}: found {matches} GameSim calls")
play.write_text(source)
coverage = {}
for call, label in [
    ('await loadTeams(Array.from(tids), conditions)', 'loadTeams'),
    ('await writePlayerStats(results, conditions)', 'writePlayerStats'),
    ('await writeTeamStats(result)', 'writeTeamStats'),
    ('await writeGameStats(result, att, conditions)', 'writeGameStats'),
    ('await advStats()', 'advancedStats'),
    ('await team.checkRosterSizes("other")', 'checkOtherRosters'),
    ('await team.checkRosterSizes("user")', 'checkUserRoster'),
    ('await team.updateClinchedPlayoffs(false, conditions)', 'playoffClinches'),
    ('await processDayOver(conditions, pidsInjuredOneGameOrLess, updateEvents)', 'processDayOver'),
    ('await toUI("realtimeUpdate", [updateEvents])', 'uiRealtimeRoundTrip'),
    ('await toUI("realtimeUpdate", [events])', 'uiCoalescedRoundTrip'),
]:
    coverage[label] = timed_call(play, call, label, label in {"loadTeams", "advancedStats"})
cache = worker / "db/Cache.ts"
insert_import(cache, "perfAsync, perfCount, perfSync", "../util/performanceAuditTap.ts")
for call in ("await transaction.done;", "await tx.done;"):
    if call in cache.read_text():
        coverage["idbCommitWait"] = timed_call(cache, call.removesuffix(";"), "idbCommitWait")
        break
queued = "captured.set(store, { deletes, records, tokens });"
if queued in cache.read_text():
    only(cache, queued, queued + '''
                perfCount("dirtyRecords." + store, records.size);
                perfCount("pendingDeletes." + store, deletes.size);''')
    source = cache.read_text()
    start = source.index("\t\t\tfor (const store of stores) {", source.index("const captured = new Map<"))
    end = source.index('\t\t\tawait perfAsync("idbCommitWait"', start)
    source = source[:start] + '\t\t\tperfSync("idbQueue", () => {\n' + source[start:end] + '\t\t\t});\n' + source[end:]
    cache.write_text(source)
    coverage["idbQueue"] = True
capture = "value: existed ? cloneCheckpointRecord(this._data[store][id]) : undefined,"
if capture in cache.read_text():
    only(cache, capture, 'value: existed ? perfSync("checkpointClone", () => cloneCheckpointRecord(this._data[store][id])) : undefined,')
    coverage["checkpointClone"] = True
else:
    restricted = re.search(
        r'\? snapshotDayPlayer\(this\._data\[store\]\[id\], checkpoint\.gameDaySeason\)\n'
        r'(\t+): cloneCheckpointRecord\(this\._data\[store\]\[id\]\)',
        cache.read_text(),
    )
    if restricted:
        only(cache, restricted.group(0),
             '? perfSync("checkpointClone.players", () => snapshotDayPlayer(this._data[store][id], checkpoint.gameDaySeason!))\n'
             + restricted.group(1) + ': perfSync("checkpointClone." + store, () => cloneCheckpointRecord(this._data[store][id]))')
        coverage["checkpointClone"] = True
batch_snapshot = re.search(r"const snapshots = (snapshotDayPlayers\([\s\S]*?\));", cache.read_text())
if batch_snapshot:
    expression = batch_snapshot.group(1).replace("checkpoint.gameDaySeason,", "checkpoint.gameDaySeason!,")
    only(cache, batch_snapshot.group(0),
         f'const snapshots = perfSync("checkpointClone.players", () => {expression});')
    coverage["checkpointCloneBatch"] = True
consolidation = 'await compactPlayerJournal(leagueDB, g.get("season"))'
if consolidation in cache.read_text():
    coverage["playerJournalCompact"] = timed_call(cache, consolidation, "playerJournalCompact")
diff_player = "diffPlayerForJournal(before.value, record)"
if diff_player in cache.read_text():
    only(cache, diff_player, 'perfSync("playerJournalDiff", () => diffPlayerForJournal(before.value, record))')
    coverage["playerJournalDiff"] = True

load = worker / "core/game/loadTeams.ts"
if "const effective = getGameEffectiveBasketballMinutes({" in load.read_text():
    insert_import(load, "perfSync", "../../util/performanceAuditTap.ts")
    source = load.read_text()
    source, count = re.subn(
        r"const effective = (getGameEffectiveBasketballMinutes\(\{[\s\S]*?\n\t\t\}\));",
        r'const effective = perfSync("rotationEffectiveMinutes", () => \1);', source)
    if count != 1:
        raise ValueError("could not locate custom game rotation")
    load.write_text(source)
    coverage["rotationEffectiveMinutes"] = True

rotation = worker / "core/team/planYoungRotation.basketball.ts"
if rotation.exists():
    insert_import(load, "perfSync as perfYoung", "../../util/performanceAuditTap.ts")
    source, count = re.subn(r"(?m)^(\t+)planYoungRotation\(([\s\S]*?)\n\1\);",
                            r'\1perfYoung("youngRotation", () => planYoungRotation(\2\n\1));', load.read_text())
    if count != 1:
        raise ValueError("could not locate young-player rotation")
    load.write_text(source)
    coverage["youngRotation"] = True

to_ui = worker / "util/toUI.ts"
insert_import(to_ui, "perfAsync", "./performanceAuditTap.ts")
ui_call = next(line.strip() for line in to_ui.read_text().splitlines()
               if "return promiseWorker.postMessage([name, ...args], conditions.hostID)" in line)
only(to_ui, ui_call, '''
    if (name === "realtimeUpdate" || name === "mergeGames" || name === "updateLocal") {
        return perfAsync("toUI." + String(name), () =>
            promiseWorker.postMessage([name, ...args], conditions.hostID)) as any;
    }
    ''' + ui_call)

ui = root / "src/ui/util/toWorker.ts"
ui_return = next(line.strip() for line in ui.read_text().splitlines()
                 if "return promiseWorker.postMessage([type, name, param])" in line)
ui_start = ui_return.replace("return ", "const result = ", 1)
only(ui, ui_return, ui_start + '''
    const tap = (globalThis as any).__bbgmBrowserPerf;
    if (tap?.click !== undefined && (type === "main" || (type === "playMenu" && name === "day"))) {
        const began = performance.now();
        const report = (success: boolean) => {
            const time = performance.now();
            tap.requests.push({type, name: String(name), began, time, success});
            if (type === "playMenu" && name === "day") {
                tap.workerReturned = time;
                requestAnimationFrame(() => requestAnimationFrame(() => { tap.paint = performance.now(); }));
            }
        };
        void result.then(() => report(true), () => report(false));
    }
    return result;''')
if scenario == "k-active":
    with ui.open("a") as handle:
        handle.write('\n(globalThis as any).__bbgmPerfToWorker = toWorker;\n')

import json
print(json.dumps(coverage, sort_keys=True))
