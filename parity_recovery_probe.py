"""Pause a real continuous request at a completed day for recovery probes."""
from pathlib import Path
import sys

root = Path(sys.argv[1]) / "src/worker"
tap = root / "util/performanceAuditTap.ts"
with tap.open("a") as f:
    f.write("""
let completedProbeDays = 0;
let pauseAtDay = 0;
let releaseGameDay: (() => void) | undefined;
export const setDayGate = (day: number) => {
    completedProbeDays = 0;
    pauseAtDay = day;
};
export const getDayGate = () => ({completed: completedProbeDays, paused: !!releaseGameDay});
export const releaseDayGate = () => releaseGameDay?.();
export async function pauseAtCheckpoint() {
    if (pauseAtDay > 0 && ++completedProbeDays === pauseAtDay) {
        await new Promise<void>(resolve => { releaseGameDay = resolve; });
        releaseGameDay = undefined;
        pauseAtDay = 0;
    }
}
""")

run = root / "core/game/runDay.ts"
s = run.read_text()
anchor = "\t\tawait notifications.commit();"
if s.count(anchor) != 1:
    raise ValueError("game-day completion anchor is missing")
run.write_text('import { pauseAtCheckpoint } from "../../util/performanceAuditTap.ts";\n' +
               s.replace(anchor, anchor + "\n\t\tawait pauseAtCheckpoint();"))

# Pipelined days become durable and visible in the day pipeline instead.
pipeline = root / "core/game/dayCommitPipeline.ts"
if pipeline.exists():
    s = pipeline.read_text()
    anchor = "\tawait p.notifications.commit();\n};"
    if s.count(anchor) != 1:
        raise ValueError("pipelined day completion anchor is missing")
    pipeline.write_text('import { pauseAtCheckpoint } from "../../util/performanceAuditTap.ts";\n' +
                        s.replace(anchor, "\tawait p.notifications.commit();\n\tawait pauseAtCheckpoint();\n};"))

menu = root / "api/playMenu.ts"
s = menu.read_text()
anchor = "const playMenu = {"
if s.count(anchor) != 1:
    raise ValueError("play menu anchor is missing")
advance = """        await game.play(days, conditions);
        await idb.cache.flush();"""
if s.count(advance) != 1:
    raise ValueError("recovery command anchor is missing")
s = s.replace(advance, """        await perfDay(async () => {
            await game.play(days, conditions);
            await idb.cache.flush();
        });""")
menu.write_text('import { setDayGate, getDayGate, releaseDayGate } from "../util/performanceAuditTap.ts";\n' +
    s.replace(anchor, anchor + """
    perfSetDayGate: async (day: number) => setDayGate(day),
    perfProtectHistoricalStats: async () => {
        const season = g.get("season");
        const visited = new WeakSet<object>();
        const freeze = (value: unknown) => {
            if (!value || typeof value !== "object" || ArrayBuffer.isView(value) || visited.has(value)) return;
            visited.add(value);
            for (const child of Object.values(value)) freeze(child);
            Object.freeze(value);
        };
        let protectedRows = 0;
        for (const { stats } of await idb.cache.players.getAll()) {
            for (let i = 0; i < stats.length - 1 && stats[i]?.season < season; i++) {
                freeze(stats[i]);
                protectedRows++;
            }
        }
        return protectedRows;
    },
    perfReadDayGate: async () => ({...getDayGate(),
        cachedGames: (await idb.cache.games.getAll()).filter(game => game.season === g.get("season")).length}),
    perfReleaseDayGate: async () => releaseDayGate(),
    perfCloseWorker: async () => {
        setTimeout(() => (self as unknown as {close: () => void}).close(), 0);
    },
    perfAbortNextPlayerJournal: async () => {
        const add = IDBObjectStore.prototype.add;
        IDBObjectStore.prototype.add = function (value, key) {
            if (this.name === "playerDayJournal") {
                IDBObjectStore.prototype.add = add;
                this.transaction.abort();
                throw new Error("Injected day-journal transaction abort");
            }
            return add.call(this, value, key);
        };
    },
"""))
