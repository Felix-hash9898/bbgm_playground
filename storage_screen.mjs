import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { gunzipSync } from "node:zlib";
import { chromium } from "playwright";

const [fixturePath, output] = process.argv.slice(2);
const bytes = await readFile(fixturePath);
const fixture = JSON.parse(gunzipSync(bytes));
const season = fixture.gameAttributes.season;
assert(Number.isInteger(season));
const roster = fixture.players.filter(p => p.tid >= 0);
const freeAgents = fixture.players.filter(p => p.tid === -1);
const dailyPids = [...roster, ...freeAgents.slice(0, 188)].map(p => p.pid);
const lastGames = fixture.games.slice(-105);
assert(lastGames.length >= 105);
const server = createServer((_req, res) => res.end("<!doctype html><title>Storage screen</title>"));
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const browser = await chromium.launch({headless: true});
const modes = ["full", "packed", "separate", "batch7"];
const variants = ["actual", "shorter", "longer"];
const results = [];
try {
	const page = await browser.newPage();
	await page.goto("http://127.0.0.1:" + server.address().port);
	await page.evaluate(({ players, lastGames, dailyPids, season }) => {
		globalThis.fixture = { players, lastGames, dailyPids, season };
	}, {players: fixture.players, lastGames, dailyPids, season});

	for (let repeat = 0; repeat < 4; repeat++) {
		const order = modes.map((_, i) => modes[(i + repeat) % modes.length]);
		for (const variant of repeat % 2 === 0 ? variants : variants.toReversed()) {
			for (const mode of order) {
				const row = await page.evaluate(async ({ repeat, variant, mode }) => {
					const { players, lastGames, dailyPids, season } = globalThis.fixture;
					const request = req => new Promise((resolve, reject) => {
						req.onsuccess = () => resolve(req.result);
						req.onerror = () => reject(req.error);
					});
					const done = tx => new Promise((resolve, reject) => {
						tx.oncomplete = resolve;
						tx.onabort = () => reject(tx.error ?? new Error("aborted"));
					});
					const name = "__storageScreen";
					const open = indexedDB.open(name, 1);
					open.onupgradeneeded = () => {
						const database = open.result;
						const players = database.createObjectStore("players", {keyPath: "pid"});
						players.createIndex("draft.year, retiredYear", ["draft.year", "retiredYear"]);
						players.createIndex("statsTids", "statsTids", {multiEntry: true});
						for (const key of ["tid", "hof", "noteBool", "srID", "watch"]) players.createIndex(key, key);
						const games = database.createObjectStore("games", {keyPath: "gid"});
						games.createIndex("noteBool", "noteBool");
						games.createIndex("season", "season");
						database.createObjectStore("schedule", {keyPath: "gid"});
						database.createObjectStore("history");
					};
					let database = await request(open);
					try {
						const entries = players.map(p => {
							const previous = p.stats.filter(s => s.season < season);
							let stats = p.stats;
							if (variant === "shorter") stats = stats.filter(s => s.season >= season - 2);
							if (variant === "longer") stats = [...previous.map(s => ({...s, season: s.season - 30})), ...stats];
							const splitAt = stats.findIndex(s => s.season >= season);
							const count = splitAt === -1 ? stats.length : splitAt;
							return [p.pid, {player: {...p, stats}, remaining: stats.slice(count), history: stats.slice(0, count)}];
						});
						const byPid = new Map(entries);
						const forWrite = (row, day) => {
							const {player, remaining, history} = row;
							const updated = {...player, gamesUntilTradable: day};
							if (day > 0 && remaining.length > 0) {
								updated.stats = player.stats.slice();
								const i = player.stats.length - 1;
								updated.stats[i] = {...updated.stats[i], gp: updated.stats[i].gp + day};
							}
							if (mode === "packed" || mode === "separate") {
								updated.stats = updated.stats.slice(history.length);
								if (mode === "packed") updated.history = JSON.stringify(history);
							}
							return updated;
						};
						const startSetup = performance.now();
						const setup = database.transaction(["players", "history", "schedule"], "readwrite");
						const setupDone = done(setup);
						for (const [pid, row] of entries) {
							setup.objectStore("players").put(forWrite(row, 0));
							if (mode === "separate") setup.objectStore("history").put(row.history, pid);
						}
						for (const {gid} of lastGames) setup.objectStore("schedule").put({gid});
						await setupDone;
						const setupMs = performance.now() - startSetup;
						const check = database.transaction(["players", "schedule"], "readwrite");
						const aborted = done(check).then(() => false, () => true);
						check.objectStore("players").put(forWrite(byPid.get(dailyPids[0]), 1));
						check.objectStore("schedule").delete(lastGames[0].gid);
						check.abort();
						assertions(await aborted, "injected transaction must abort");
						const verify = database.transaction(["players", "schedule"]);
						const [unchanged, stillScheduled] = await Promise.all([
							request(verify.objectStore("players").get(dailyPids[0])),
							request(verify.objectStore("schedule").get(lastGames[0].gid)),
						]);
						assertions(unchanged.gamesUntilTradable === 0 && stillScheduled !== undefined, "abort must restore both stores");
						const samples = [];
						const write = async (firstDay, lastDay) => {
							const start = performance.now();
							const tx = database.transaction(["players", "games", "schedule"], "readwrite");
							const stable = done(tx);
							for (const pid of dailyPids) tx.objectStore("players").put(forWrite(byPid.get(pid), lastDay));
							for (const game of lastGames.slice((firstDay - 1) * 15, lastDay * 15)) {
								tx.objectStore("games").put(game);
								tx.objectStore("schedule").delete(game.gid);
							}
							const queued = performance.now();
							await stable;
							samples.push({firstDay, lastDay, queueMs: queued - start, commitMs: performance.now() - queued});
						};
						if (mode === "batch7") await write(1, 7);
						else for (let day = 1; day <= 7; day++) await write(day, day);

						const reopen = performance.now();
						database.close();
						database = await request(indexedDB.open(name));
						const verifyAfter = database.transaction(["players", "history", "games", "schedule"]);
						const [stored, old, remainingSchedule, games] = await Promise.all([
							request(verifyAfter.objectStore("players").getAll()),
							request(verifyAfter.objectStore("history").getAll()),
							request(verifyAfter.objectStore("schedule").count()),
							request(verifyAfter.objectStore("games").count()),
						]);
						assertions(remainingSchedule === 0 && games === lastGames.length, "game and schedule recovery must match");
						const daily = new Set(dailyPids);
						let bytes = 0;
						const encoder = new TextEncoder();
						for (let i = 0; i < stored.length; i++) {
							const p = stored[i];
							if (daily.has(p.pid)) bytes += encoder.encode(JSON.stringify(p)).length;
							const row = byPid.get(p.pid);
							const expected = {...row.player, gamesUntilTradable: daily.has(p.pid) ? 7 : 0};
							if (daily.has(p.pid) && row.remaining.length > 0) {
								expected.stats = row.player.stats.slice();
								const end = expected.stats.length - 1;
								expected.stats[end] = {...expected.stats[end], gp: expected.stats[end].gp + 7};
							}
							if (mode === "separate") p.stats = [...old[i], ...p.stats];
							if (mode === "packed") {
								p.stats = [...JSON.parse(p.history), ...p.stats];
								delete p.history;
							}
							assertions(JSON.stringify(p) === JSON.stringify(expected), "recovered player differs");
						}
						return {repeat, variant, mode, rows: dailyPids.length, bytes, setupMs, verifyMs: performance.now() - reopen, samples};
					} finally {
						database.close();
						await request(indexedDB.deleteDatabase(name));
					}
					function assertions(trueValue, message) {
						if (!trueValue) throw new Error(message);
					}
				}, {repeat, variant, mode});
				results.push(row);
				console.log(JSON.stringify({variant, mode, repeat, ms: Math.round(row.samples.reduce((sum, s) => sum + s.queueMs + s.commitMs, 0))}));
				await writeFile(output, JSON.stringify({
					fixtureSha256: createHash("sha256").update(bytes).digest("hex"),
					environment: {chromium: browser.version(), node: process.version},
					results,
				}, null, 2));
			}
		}
	}
} finally {
	await browser.close();
	server.close();
}
