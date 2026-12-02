"""Add checkpoint controls and optional storage meters to an instrumented build."""

import json
from pathlib import Path
import re
import sys


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f"{path}: expected one anchor {before!r}")
    path.write_text(source.replace(before, after))


root = Path(sys.argv[1])
worker = root / "src/worker"
menu = worker / "api/playMenu.ts"
tap = worker / "util/performanceAuditTap.ts"
replace(tap, "let draws = 0;", "let draws = 0;\nlet nextSeed = 20261129;\nlet measureStorage = false;\n"
        "let boundaries: {at: number; games: number}[] = [];\nlet measuredStart = 0;\n"
        "let historySliceSeason: number | undefined;")
replace(tap, "Math.random = seedRandom(20261129);", "Math.random = seedRandom(nextSeed);")
replace(tap, "const begin = performance.now();", "const begin = performance.now();\n    measuredStart = begin;\n    boundaries = [];")
replace(tap, "stages: active, draws, success", "stages: active, draws, seed: nextSeed, success, boundaries")
with tap.open("a") as output:
    output.write('''
export function perfSettings({seed, storage, historySeason}: {seed: number; storage: boolean; historySeason?: number}) {
    nextSeed = seed;
    measureStorage = storage;
    historySliceSeason = historySeason;
}

export function perfGameDayBoundary() {
    if (active) boundaries.push({at: performance.now() - measuredStart, games: active.GameSim?.calls ?? 0});
}

const encoder = new TextEncoder();
function rowBytes(row: unknown) {
    const serialized = JSON.stringify(row);
    return serialized === undefined ? 0 : encoder.encode(serialized).byteLength;
}

// Install on the worker's native IDB objects only. Byte accounting is opt-in
// and runs in its own diagnostic sample outside the primary latency curve.
function traceRequest(target: typeof IDBObjectStore.prototype | typeof IDBIndex.prototype, method: string) {
    const original = (target as any)[method];
    if (typeof original !== "function") return;
    (target as any)[method] = function (...args: any[]) {
        if (!active || (!measureStorage && historySliceSeason === undefined)) return original.apply(this, args);
        const store = this instanceof IDBIndex ? this.objectStore.name : this.name;
        // Only on labeled sacrificial controls. Do not mutate the simulation's
        // live players or strip any data from the normal build or real inputs.
        if (method === "put" && store === "players" && historySliceSeason !== undefined) {
            const player = args[0];
            const season = historySliceSeason;
            args[0] = {...player, stats: player.stats.filter((row: {season: number}) => row.season >= season)};
        }
        if (!measureStorage) return original.apply(this, args);
        const sample = active;
        const prefix = "idb." + store + ".";
        perfCount(prefix + method + ".requests", 1);
        if (method === "put" || method === "add") {
            perfCount(prefix + "put.rows", 1);
            const archive = args[0]?.playerStatsHistoryV1;
            const bytes = archive instanceof Uint8Array
                ? rowBytes({...args[0], playerStatsHistoryV1: undefined}) + archive.byteLength : rowBytes(args[0]);
            perfCount(prefix + "put.jsonBytes", bytes);
            if (store === "players") {
                const player = args[0];
                const group = player.tid >= 0 ? "rostered" : player.tid === -1 ? "freeAgents" : "other";
                perfCount(prefix + group + ".put.rows", 1);
                perfCount(prefix + group + ".put.jsonBytes", bytes);
                if (archive instanceof Uint8Array) {
                    perfCount(prefix + "history.archiveBytes", archive.byteLength);
                }
                for (const key of ["stats", "ratings", "awards", "transactions", "salaries"]) {
                    perfCount(prefix + group + "." + key + ".jsonBytes", rowBytes(player[key]));
                }
            }
        }
        const request: IDBRequest = original.apply(this, args);
        if (method === "get" || method === "getAll" || method === "getAllRecords" || method === "openCursor") {
            const onRead = () => {
                if (active !== sample || request.result === undefined || request.result === null) return;
                const rows = method === "getAllRecords" ? request.result.map((record: {value: unknown}) => record.value)
                    : method === "getAll" ? request.result
                    : [method === "openCursor" ? request.result.value : request.result];
                perfCount(prefix + "read.rows", rows.length);
                for (const row of rows) perfCount(prefix + "read.jsonBytes", rowBytes(row));
            };
            request.addEventListener("success", onRead, {once: method !== "openCursor"});
        }
        return request;
    };
}
for (const method of ["get", "getAll", "getAllRecords", "count", "getKey", "getAllKeys", "openCursor", "openKeyCursor"]) {
    traceRequest(IDBObjectStore.prototype, method);
    traceRequest(IDBIndex.prototype, method);
}
for (const method of ["put", "add", "delete", "clear"]) traceRequest(IDBObjectStore.prototype, method);

export async function perfPhase<T>(phase: number, run: () => Promise<T>): Promise<T> {
    const started = performance.now();
    let success = false;
    try {
        const result = await perfAsync("phase." + phase, run);
        success = true;
        return result;
    } finally {
        void fetch(new URL("/__perf/phase", self.location.href), {
            method: "POST", body: JSON.stringify({phase, ms: performance.now() - started, success}),
        }).catch(() => {});
    }
}
''')

menu_source = menu.read_text()
phase_busy = 'lock.get("newPhase")' if "\n\tlock," in menu_source else "false"
auto_play_source = (worker / "core/league/autoPlay.ts").read_text()
native_start = "export const startAutoPlay =" in auto_play_source
start_auto_import = ('import { startAutoPlay as perfStartNativeAutoPlay } from "../core/league/autoPlay.ts";\n'
                     if native_start else "")
start_auto_code = '''void perfStartNativeAutoPlay(season, phase, conditions).catch(error => {
            perfAutoError = String(error);
        });''' if native_start else '''local.autoPlayUntil = {season, phase, start: Date.now()};
        void league.autoPlay(conditions).catch(error => {
            perfAutoError = String(error);
            local.autoPlayUntil = undefined;
        });'''
menu.write_text(start_auto_import + 'import { league, team } from "../core/index.ts";\n'
                'import { perfSettings } from "../util/performanceAuditTap.ts";\n' + menu_source)
replace(menu, 'const playMenu = {', '''let perfAutoError: string | undefined;
const playMenu = {
    perfProgress: async () => ({season: g.get("season"), phase: g.get("phase"),
        auto: !!local.autoPlayUntil, autoError: perfAutoError, cacheStatus: idb.cache._status,
        phaseBusy: PERF_PHASE_BUSY, gameOver: g.get("gameOver")}),
    perfState: async () => {
        const season = g.get("season");
        const phase = g.get("phase");
        const schedule = await idb.cache.schedule.getAll();
        const players = await idb.cache.players.getAll();
        return {
            season, phase, scheduled: schedule.length,
            gameDays: new Set(schedule.filter(row => row.homeTid >= 0 && row.awayTid >= 0).map(row => row.day)).size,
            calibratedPlayers: players.filter(p => p.tid >= 0 && (p as any).basketballOffense?.season === season).length,
            auto: !!local.autoPlayUntil, autoError: perfAutoError,
        };
    },
    perfSettings: async (settings: Parameters<typeof perfSettings>[0]) => perfSettings(settings),
    perfAdvance: async ({days}: {days: number}, conditions: Conditions) => {
        await game.play(days, conditions);
        await idb.cache.flush();
    },
    perfAuto: async ({season, phase}: {season: number; phase: typeof PHASE.PRESEASON}, conditions: Conditions) => {
        if (local.autoPlayUntil) throw new Error("autoplay is already active");
        perfAutoError = undefined;
        PERF_START_AUTOPLAY
    },
    perfPrepareOpening: async () => {
        if (g.get("phase") !== PHASE.REGULAR_SEASON) throw new Error("Opening preparation requires the regular season");
        const issue = await team.checkRosterSizes("user");
        if (!issue) return {rosterRepaired: false};
        // Apply the native AI roster rules on this benchmark copy only.
        const spectator = g.get("spectator");
        await league.setGameAttributes({spectator: true});
        try {
            await team.checkRosterSizes("other");
        } finally {
            await league.setGameAttributes({spectator});
        }
        const remaining = await team.checkRosterSizes("user");
        if (remaining) throw new Error("Opening roster is still outside native limits");
        return {rosterRepaired: true, reason: issue.includes("maximum") ? "above-max" : "below-min-or-invalid"};
    },
    perfFlush: async () => idb.cache.flush(),'''.replace("PERF_PHASE_BUSY", phase_busy)
                                                .replace("PERF_START_AUTOPLAY", start_auto_code))
replace(menu, 'await playAmount("week", conditions);', 'await perfDay(() => playAmount("week", conditions));')
if (worker / "core/contracts/contractOptionDecisions.ts").exists():
    menu.write_text('import { decideUserTeamOption, getPendingUserTeamOptions } '
                    'from "../core/contracts/contractOptionDecisions.ts";\n' + menu.read_text())
    replace(menu, '    perfFlush: async () => idb.cache.flush(),', '''    perfExerciseTeamOptions: async () => {
        if (g.get("phase") !== PHASE.RESIGN_PLAYERS || local.autoPlayUntil) return 0;
        const options = (await getPendingUserTeamOptions()).sort((a, b) => a.pid - b.pid);
        for (const {pid} of options) {
            const error = await decideUserTeamOption({exercise: true, pid});
            if (error) throw new Error(error);
        }
        await idb.cache.flush();
        return options.length;
    },
    perfFlush: async () => idb.cache.flush(),''')
news = worker / "views/news.ts"
if 'export const getDashboardNews' in news.read_text():
    menu.write_text('import { getDashboardNews, processEvents } from "../views/news.ts";\n' + menu.read_text())
    replace(menu, '    perfFlush: async () => idb.cache.flush(),', '''    perfVerifyNews: async () => {
        const compare = async (season: number) => {
            const all = await idb.getCopies.events({season});
            const baseline = await processEvents(all.reverse(), {limit: 8});
            const actual = await getDashboardNews(season, 8);
            return JSON.stringify(actual) === JSON.stringify(baseline);
        };
        const season = g.get("season");
        const current = await compare(season);
        const previous = await compare(season - 1);
        const resumeAutoFlush = idb.cache.pauseAutoFlush();
        const checkpoint = idb.cache.beginMutationCheckpoint();
        let pending;
        try {
            await idb.cache.events.add({season, type: "injured", score: 50, text: "Benchmark-only pending event"} as any);
            pending = await compare(season);
        } finally {
            checkpoint.rollback();
            resumeAutoFlush();
        }
        const descriptor = Object.getOwnPropertyDescriptor(IDBIndex.prototype, "getAllRecords");
        let legacy;
        if (descriptor?.configurable) {
            try {
                Reflect.deleteProperty(IDBIndex.prototype, "getAllRecords");
                legacy = await compare(season);
            } finally {
                Object.defineProperty(IDBIndex.prototype, "getAllRecords", descriptor);
            }
        }
        return {current, previous, pending, legacy};
    },
    perfFlush: async () => idb.cache.flush(),''')

ui = root / "src/ui/util/toWorker.ts"
source = ui.read_text().replace('type === "playMenu" && name === "day"',
                                 'type === "playMenu" && (name === "day" || name === "week")')
ui.write_text(source)
with ui.open("a") as output:
    output.write('''

(globalThis as any).__bbgmPerfToWorker = toWorker;
(globalThis as any).__bbgmPerfExport = async (stores: string[]) => {
    const {default: makeExportStream} = await import("./makeExportStream.ts");
    const stream = await makeExportStream(stores as any, {compressed: true, name: "Longitudinal checkpoint"});
    const compressed = stream.pipeThrough(new TextEncoderStream()).pipeThrough(new CompressionStream("gzip"));
    const response = await fetch("/__perf/checkpoint", {method: "POST", body: await new Response(compressed).blob()});
    if (!response.ok) throw new Error(`checkpoint rejected: ${response.status}`);
};
''')

history_storage = root / "src/common/playerStatsStorage.ts"
if history_storage.exists():
    with ui.open("a") as output:
        output.write("""
import { restorePlayerStats } from "../../common/playerStatsStorage.ts";
(globalThis as any).__bbgmPerfRestorePlayerStats = restorePlayerStats;
""")

coverage = {"storage": True, "checkpointExport": True, "historyStorage": history_storage.exists()}
dashboard = worker / "views/leagueDashboard.ts"
view_call = 'await updateNewsFeed(inputs, updateEvents)'
if view_call in dashboard.read_text():
    replace(dashboard, view_call, 'await perfAsync("dashboardNews", () => updateNewsFeed(inputs, updateEvents))')
    dashboard.write_text('import { perfAsync } from "../util/performanceAuditTap.ts";\n' + dashboard.read_text())
headlines = root / "src/ui/views/LeagueDashboard/Headlines.tsx"
headlines_anchor = 'const Headlines = ({ events, season, teams, userTid }: HeadlinesProps) => {'
if headlines.exists() and headlines_anchor in headlines.read_text():
    replace(headlines, headlines_anchor, headlines_anchor + '\n\t(globalThis as any).__bbgmPerfHeadlines = events.map(({eid, season, score, text}) => ({eid, season, score, text}));')
play = worker / "core/game/play.ts"
replace(play, 'const cbPlayGames = async () => {', 'const cbPlayGames = async () => {\n\t\tperfGameDayBoundary();')
play.write_text('import { perfGameDayBoundary } from "../../util/performanceAuditTap.ts";\n' + play.read_text())
cache = worker / "db/Cache.ts"
source = cache.read_text()
source = source.replace('this._refreshIndexes(store);', 'perfSync("cache.reindex." + store, () => this._refreshIndexes(store));')
source = source.replace('const rows = Object.values(this._data[store]);', 'const rows = Object.values(this._data[store]);\n'
                        '        perfCount("cache.getAll." + store + ".rows", rows.length);')
source = source.replace('perfSync("checkpointClone", () => cloneCheckpointRecord(this._data[store][id]))',
                        'perfSync("checkpointClone." + store, () => cloneCheckpointRecord(this._data[store][id]))')
if history_storage.exists():
    source = source.replace("storePlayerStats(record, historySeason)", 'perfSync("historyEncoding", () => storePlayerStats(record, historySeason))')
cache.write_text(source)
for path, pattern, label in [
    (worker / "core/freeAgents/decreaseDemands.ts", r"const decreaseDemands = async \(", "freeAgentDaily"),
    (worker / "core/phase/newPhase.ts", r"await ((?:phaseChangeInfo|doPhaseChange)\[phase\](?:\.func)?\(conditions[^\n;]*\))", "phaseHandler"),
]:
    if not path.exists():
        coverage[label] = False
        continue
    source = path.read_text()
    if label == "phaseHandler":
        source, found = re.subn(pattern, r'await perfPhase(phase, () => \1)', source)
        if found:
            path.write_text('import { perfPhase } from "../../util/performanceAuditTap.ts";\n' + source)
    else:
        found = len(re.findall(pattern, source))
        if found == 1:
            source = source.replace("export default decreaseDemands;", '''export default (...args: Parameters<typeof decreaseDemands>) =>
    perfAsync("freeAgentDaily", () => decreaseDemands(...args));''')
            path.write_text('import { perfAsync } from "../../util/performanceAuditTap.ts";\n' + source)
    coverage[label] = bool(found)
print(json.dumps(coverage, sort_keys=True))
