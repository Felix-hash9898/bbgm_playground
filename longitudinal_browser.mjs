import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createWriteStream } from "node:fs";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { availableParallelism, cpus } from "node:os";
import { extname, join, resolve } from "node:path";
import { pipeline } from "node:stream/promises";
import { gunzipSync, gzipSync } from "node:zlib";
import { startProfile } from "./profile.mjs";

const [rootArg, fixture, output] = process.argv.slice(2);
const root = resolve(rootArg);
const playwrightRoot = process.env.BBGM_LONG_PLAYWRIGHT_ROOT ?? "playground";
const { chromium } = createRequire(join(root, playwrightRoot, "package.json"))("playwright");
const variants = (process.env.BBGM_LONG_VARIANTS ?? "playground,growth-k,official").split(",");
const fourWay = process.env.BBGM_LONG_FOUR_WAY === "1";
const fourWayModes = (process.env.BBGM_LONG_MODES ?? "season,day,week,month").split(",");
const parityRecovery = process.env.BBGM_LONG_PARITY_RECOVERY === "1";
const parityProfile = process.env.BBGM_LONG_PARITY_PROFILE === "1";
const protectHistoricalStats = process.env.BBGM_LONG_PROTECT_HISTORY === "1";
const nextSeasonReplay = process.env.BBGM_LONG_NEXT_SEASON === "1";
// After the next-season week, also play the rest of that regular season and its playoffs (dumped like any sample).
const nextSeasonFull = process.env.BBGM_LONG_NEXT_SEASON_FULL === "1";
const retainedJournal = variant => [
	"parity-retained", "growth-k-parity", "parity-hotspots", "parity-fields", "parity-packed", "parity-batch-copy",
	"playground-deep", "growth-k-deep",
].includes(variant) || /^(pd|kd|e|ke|k)\d/.test(variant) || variant.endsWith("-eq") ||
	/^mk/.test(variant); // main (Growth) family: m0 = main, mg, mk* = main + chain
// Equivalence bisect options. All default off so earlier workflows replay unchanged.
const sizeFilter = process.env.BBGM_LONG_SIZES?.split(",");
const detailAll = process.env.BBGM_LONG_DETAIL_ALL === "1";
const dumpRoot = process.env.BBGM_LONG_DUMP_DIR;
const profileModes = process.env.BBGM_LONG_PROFILE_MODES?.split(",");
const profileVariants = process.env.BBGM_LONG_PROFILE_VARIANTS?.split(",");
const profiled = (mode, variant) => !!profileModes?.includes(mode) && (profileVariants?.includes(variant) ?? true);
const verifyHistory = process.env.BBGM_LONG_VERIFY_HISTORY === "1";
const pilot = process.env.BBGM_LONG_PILOT === "1";
const holdout = process.env.BBGM_LONG_HOLDOUT;
const payloadProbe = process.env.BBGM_LONG_PAYLOAD_PROBE === "1";
const payloadOnly = process.env.BBGM_LONG_PAYLOAD_ONLY === "1";
const verifyNews = process.env.BBGM_LONG_VERIFY_NEWS === "1";
const runRestarts = process.env.BBGM_LONG_NATIVE_RESTARTS !== "0";
const latestPhasesOnly = process.env.BBGM_LONG_LATER_CHECKPOINTS === "1";
const payloadTimingPairs = Number(process.env.BBGM_LONG_PAYLOAD_TIMING_PAIRS ?? (latestPhasesOnly ? 2 : 4));
assert(Number.isInteger(payloadTimingPairs) && payloadTimingPairs >= 2 && payloadTimingPairs % 2 === 0,
	"payload timing requires an even number of pairs");
assert(!payloadOnly || (holdout && payloadProbe), "payload-only mode requires a named fixture and the payload probe");
const repeats = Number(process.env.BBGM_LONG_REPEATS ?? 3);
const traces = process.env.BBGM_LONG_TRACE === "1";
const initial = await readFile(fixture);
const file = JSON.parse(gunzipSync(initial));
const attr = (key) => {
	const value = file.gameAttributes[key];
	return Array.isArray(value) ? value.at(-1)?.value : value;
};
const userTid = attr("userTid");
const startSeason = attr("season");
assert(Number.isInteger(userTid) && Number.isInteger(startSeason));
const stores = ["players", "releasedPlayers", "awards", "teams", "teamSeasons", "teamStats",
	"headToHeads", "schedule", "playoffSeries", "draftPicks", "gameAttributes", "trade", "negotiations",
	"draftLotteryResults", "messages", "playerFeats", "allStars", "scheduledEvents", "seasonLeaders",
	"savedTrades", "savedTradingBlock", "events", "games"];
const types = new Map([[".html", "text/html"], [".js", "text/javascript"], [".css", "text/css"],
	[".json", "application/json"], [".svg", "image/svg+xml"], [".png", "image/png"], [".wasm", "application/wasm"]]);
const sha = (value) => createHash("sha256").update(value).digest("hex");
const wait = (ms) => new Promise((resolveWait) => setTimeout(resolveWait, ms));
await mkdir(output, {recursive: true});
const checkpointRoot = join(root, "dynamic-checkpoints");
await mkdir(checkpointRoot, {recursive: true});

const browser = await chromium.launch({headless: true, args: ["--disable-background-networking",
	"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"]});
const result = {
	mode: fourWay ? "four-way" : payloadOnly ? "payload-only" : holdout ? "holdout" : pilot ? "pilot" : "longitudinal",
	fixture: {sha256: sha(initial), season: startSeason, phase: attr("phase"), userTid},
	environment: {browser: browser.version(), cpu: cpus()[0]?.model, cores: availableParallelism(), node: process.version},
	checkpoints: [], samples: [], transitions: [], phaseReceipts: [], restartPairs: [], payloadPairs: [], historyPairs: [], seasonRuns: [], seasonContinuations: [], workloads: [], recoveryChecks: [], newsChecks: [], errors: [],
};
const save = () => writeFile(join(output, "longitudinal.json"), JSON.stringify(result, null, 2));

async function serve(variant) {
	const events = [];
	const app = {events, phases: [], checkpointPath: undefined};
	const server = createServer(async (req, res) => {
		try {
			const path = new URL(req.url, "http://127.0.0.1").pathname;
			if (path === "/__perf/event" || path === "/__perf/phase") {
				let raw = "";
				for await (const chunk of req) raw += chunk;
				(path === "/__perf/event" ? events : app.phases).push(JSON.parse(raw));
				res.writeHead(204).end();
				return;
			}
			if (path === "/__perf/checkpoint" && req.method === "POST" && app.checkpointPath) {
				await pipeline(req, createWriteStream(app.checkpointPath, {flags: "wx", mode: 0o600}));
				res.writeHead(204).end();
				return;
			}
			if (path === "/__perf/blank") {
				res.writeHead(200, {"Content-Type": "text/html"}).end("<!doctype html><title>Checkpoint</title>");
				return;
			}
			const asset = !extname(path) ? "/index.html" : path;
			const body = await readFile(join(root, variant, "build", asset));
			res.writeHead(200, {"Content-Type": types.get(extname(asset)) ?? "application/octet-stream"}).end(body);
		} catch {
			res.writeHead(404).end();
		}
	});
	await new Promise((bound) => server.listen(0, "127.0.0.1", bound));
	return Object.assign(app, {origin: `http://127.0.0.1:${server.address().port}`, close: () => server.close()});
}

function call(page, name, param) {
	return page.evaluate(([method, arg]) => globalThis.__bbgmPerfToWorker("playMenu", method, arg), [name, param]);
}

async function waitForTransactionReady(page) {
	for (const deadline = performance.now() + 60_000; performance.now() < deadline;) {
		if (await call(page, "perfTransactionReady")) return;
		await wait(200);
	}
	throw new Error("league transaction did not settle before preseason advanced");
}

async function openContext(app, storageState) {
	const context = await browser.newContext({serviceWorkers: "block", viewport: {width: 1365, height: 900}, storageState});
	await context.route("**/*", (route) => route.request().url().startsWith(app.origin + "/") ? route.continue() : route.abort());
	if (fourWay) await context.addInitScript(() => { globalThis.__bbgmFourWay = true; });
	const page = await context.newPage();
	page.setDefaultTimeout(25_000);
	const pageErrors = [];
	page.on("pageerror", error => pageErrors.push(`${error.name}: ${error.message}`.slice(0, 300)));
	return {context, page, pageErrors};
}

async function importLeague(app, path) {
	const {context, page, pageErrors} = await openContext(app);
	const begin = performance.now();
	try {
		await page.goto(app.origin + "/new_league");
		await page.locator("select").filter({has: page.locator('option[value="custom-rosters"]')}).selectOption("custom-rosters");
		await page.locator('input[type="file"]').setInputFiles(path);
		await page.getByText("Done!", {exact: true}).waitFor();
		await page.getByLabel("Pick your team").selectOption(String(userTid));
		await page.getByRole("button", {name: /^(?:Create|Import) League/i}).click();
		await page.waitForURL(/\/l\/\d+(?:[/?]|$)/);
		const lid = Number(new URL(page.url()).pathname.split("/")[2]);
		await page.locator("#play-button:visible").first().waitFor();
		return {context, page, lid, app, importMs: performance.now() - begin, pageErrors};
	} catch (error) {
		await context.close();
		throw error;
	}
}

async function restartFromNativeStores(session, storageState) {
	const {app, lid} = session;
	const {context, page, pageErrors} = await openContext(app, storageState);
	const start = performance.now();
	try {
		await page.goto(`${app.origin}/l/${lid}`);
		await page.locator("#play-button:visible").first().waitFor();
		return {context, page, lid, app, importMs: performance.now() - start, pageErrors};
	} catch (error) {
		await context.close();
		throw error;
	}
}

// Timing and checkpoints use different transactions. Per-store bytes are a
// reproducible UTF-8 JSON size, not the LevelDB bytes consumed on disk.
async function snapshot(session, detail, projectCurrentStats = false) {
	return session.page.evaluate(async ({lid, detail, projectCurrentStats}) => {
		const get = (request) => new Promise((resolveRequest, reject) => {
			request.onsuccess = () => resolveRequest(request.result);
			request.onerror = () => reject(request.error);
		});
		const db = await get(indexedDB.open(`league${lid}`));
		try {
			const names = Array.from(db.objectStoreNames).filter(name => name !== "playerDayJournal");
			const tx = db.transaction(names);
		const schedule = tx.objectStore("schedule");
		const attributes = tx.objectStore("gameAttributes");
		const games = tx.objectStore("games");
			const [season, phase, first, count] = await Promise.all([
				get(attributes.get("season")), get(attributes.get("phase")), get(schedule.getAll(undefined, 30)), get(games.count()),
			]);
			const state = {season: season.value, phase: phase.value, games: count,
				scheduleStart: first.map(row => [row.gid, row.day, row.homeTid, row.awayTid])};
			if (globalThis.__bbgmFourWay) {
				const [seasonGames, scheduled] = await Promise.all([
					get(games.index("season").count(season.value)), get(schedule.getAll()),
				]);
				state.seasonGames = seasonGames;
				state.scheduledGames = scheduled.filter(row => row.homeTid >= 0 && row.awayTid >= 0).length;
				state.scheduledAllStarGames = scheduled.filter(row => row.homeTid === -1 && row.awayTid === -2).length;
				state.scheduledDays = new Set(scheduled.filter(row => row.homeTid >= 0 && row.awayTid >= 0).map(row => row.day)).size;
				if (db.objectStoreNames.contains("playerDayJournal")) {
					state.playerJournalEntries = await get(db.transaction("playerDayJournal").objectStore("playerDayJournal").count());
				}
			}
			if (!detail) return state;
			const encoder = new TextEncoder();
			const entries = [];
			for (const name of names) {
				const rows = await get(db.transaction(name).objectStore(name).getAll());
				let compactRows;
				let compactBytes;
				if (name === "players" && typeof globalThis.__bbgmPerfRestorePlayerStats === "function") {
					compactRows = 0;
					compactBytes = 0;
					for (const row of rows) {
						if (row.playerStatsHistoryV1 instanceof Uint8Array) {
							compactRows++;
							compactBytes += row.playerStatsHistoryV1.byteLength;
							globalThis.__bbgmPerfRestorePlayerStats(row);
						}
					}
				}
				const bytes = encoder.encode(JSON.stringify(rows));
				const hashBytes = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
				const hash = Array.from(hashBytes, n => n.toString(16).padStart(2, "0")).join("");
				const entry = {rows: rows.length, jsonBytes: bytes.length, hash, compactRows, compactBytes};
				if (name === "players") {
					const groups = {active: {rows: 0, jsonBytes: 0}, retired: {rows: 0, jsonBytes: 0}};
					entry.playerHistory = {stats: 0, ratings: 0, awards: 0, transactions: 0};
					for (const player of rows) {
						const group = groups[player.tid >= -2 ? "active" : "retired"];
						group.rows++;
						group.jsonBytes += encoder.encode(JSON.stringify(player)).length;
						for (const key of Object.keys(entry.playerHistory)) entry.playerHistory[key] += player[key]?.length ?? 0;
					}
					entry.groups = groups;
				if (projectCurrentStats) {
					const projected = rows.map((row) => ({...row, stats: row.stats.filter(stat => stat.season >= season.value)}));
					const normalized = new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(JSON.stringify(projected))));
					entry.currentStatsHash = Array.from(normalized, n => n.toString(16).padStart(2, "0")).join("");
				}
				}
				entries.push([name, entry]);
			}
			return {...state, stores: Object.fromEntries(entries), storageEstimate: await navigator.storage.estimate()};
		} finally {
			db.close();
		}
	}, {lid: session.lid, detail, projectCurrentStats});
}

// Canonical (recursively key-sorted) per-record JSON of every logical store, for
// record- and field-level equivalence diffs between builds. Written on the runner only.
async function dumpStores(session, directory) {
	await mkdir(directory, {recursive: true});
	const names = await session.page.evaluate(async (lid) => {
		const db = await new Promise((ok, fail) => { const r = indexedDB.open(`league${lid}`); r.onsuccess = () => ok(r.result); r.onerror = () => fail(r.error); });
		try { return Array.from(db.objectStoreNames).filter(name => name !== "playerDayJournal"); } finally { db.close(); }
	}, session.lid);
	for (const name of names) {
		const lines = [];
		for (let offset = 0; ; offset += 400) {
			const chunk = await session.page.evaluate(async ({lid, name, offset}) => {
				const get = (request) => new Promise((ok, fail) => { request.onsuccess = () => ok(request.result); request.onerror = () => fail(request.error); });
				const db = await get(indexedDB.open(`league${lid}`));
				try {
					const store = db.transaction(name).objectStore(name);
					const [keys, rows] = await Promise.all([get(store.getAllKeys()), get(store.getAll())]);
					const canon = (value) => {
						if (value instanceof Uint8Array) return {__bytes: Array.from(value)};
						if (Array.isArray(value)) return value.map(canon);
						if (value && typeof value === "object") {
							const out = {};
							for (const key of Object.keys(value).sort()) if (value[key] !== undefined) out[key] = canon(value[key]);
							return out;
						}
						if (typeof value === "number" && !Number.isFinite(value)) return {__number: String(value)};
						return value;
					};
					const out = [];
					for (let i = offset; i < Math.min(rows.length, offset + 400); i++) {
						const row = rows[i];
						if (name === "players" && row?.playerStatsHistoryV1 instanceof Uint8Array && typeof globalThis.__bbgmPerfRestorePlayerStats === "function") {
							globalThis.__bbgmPerfRestorePlayerStats(row);
						}
						out.push(JSON.stringify([keys[i], canon(row)]));
					}
					return {lines: out, done: offset + 400 >= rows.length};
				} finally { db.close(); }
			}, {lid: session.lid, name, offset});
			lines.push(...chunk.lines);
			if (chunk.done) break;
		}
		await writeFile(join(directory, `${name}.jsonl.gz`), gzipSync(lines.join("\n")));
	}
}

async function metrics(session) {
	const cdp = await session.context.newCDPSession(session.page);
	try {
		await cdp.send("Performance.enable");
		const {metrics: entries} = await cdp.send("Performance.getMetrics");
		return Object.fromEntries(entries.filter(({name}) => /^(JSHeap|Nodes$|Documents$|JSEventListeners$)/.test(name))
			.map(({name, value}) => [name, value]));
	} finally {
		await cdp.detach();
	}
}

async function workerHeap(origin) {
	const cdp = await browser.newBrowserCDPSession();
	let connection;
	let timer;
	try {
		const {targetInfos} = await cdp.send("Target.getTargets");
		const active = targetInfos.find(info => info.type === "shared_worker" && info.url.startsWith(origin + "/"));
		if (!active) return {error: "SharedWorker was not visible to CDP"};
		connection = await cdp.send("Target.attachToTarget", {targetId: active.targetId, flatten: false});
		const reply = new Promise((resolveReply, reject) => {
			timer = setTimeout(() => reject(new Error("Worker heap metrics timed out")), 2500);
			cdp.on("Target.receivedMessageFromTarget", ({sessionId, message}) => {
				if (sessionId !== connection.sessionId) return;
				const packet = JSON.parse(message);
				if (packet.id === 1) resolveReply(packet.result ?? packet.error);
			});
		});
		await cdp.send("Target.sendMessageToTarget", {sessionId: connection.sessionId,
			message: JSON.stringify({id: 1, method: "Runtime.getHeapUsage"})});
		return await reply;
	} catch (error) {
		return {error: String(error)};
	} finally {
		clearTimeout(timer);
		if (connection) await cdp.send("Target.detachFromTarget", {sessionId: connection.sessionId}).catch(() => {});
		await cdp.detach();
	}
}

async function operate(session, {checkpoint, variant, mode, repetition, seed, storage = false, week = false, profile = false, historySeason, action, detail = false}) {
	const {page, app} = session;
	const before = await snapshot(session, false);
	await call(page, "perfSettings", {seed, storage, historySeason});
	const records = app.events.length;
	const name = action ?? (week ? "One week" : "One day");
	await page.evaluate((label) => {
		globalThis.__bbgmDisposeObserver?.();
		const tap = {requests: [], longTasks: []};
		globalThis.__bbgmBrowserPerf = tap;
		const meter = new PerformanceObserver(list => tap.longTasks.push(...list.getEntries().map(({startTime, duration}) => ({startTime, duration}))));
		meter.observe({type: "longtask"});
		meter.takeRecords();
		let changes;
		const listen = (event) => {
			if (!event.target.closest(".dropdown-item")?.textContent.trim().startsWith(label)) return;
			tap.click = performance.now();
			const bar = document.querySelector(".league-top-bar");
			const old = bar?.textContent;
			const completedLinks = () => Array.from(
				bar.querySelectorAll('.score-box-score a[href*="/game_log/"]'),
				link => link.getAttribute("href"),
			).join(",");
			const oldCompletedLinks = bar ? completedLinks() : undefined;
			changes = new MutationObserver(() => {
				if (bar.querySelector("[data-pending-game-score]")) {
					tap.pendingScoreMs ??= performance.now() - tap.click;
				} else if (bar.textContent !== old) {
					tap.scoreMs ??= performance.now() - tap.click;
				}
				if (completedLinks() !== oldCompletedLinks) {
					tap.committedScoreMs = performance.now() - tap.click;
					changes.disconnect();
				}
			});
			if (bar) changes.observe(bar, {subtree: true, childList: true, characterData: true});
		};
		document.addEventListener("click", listen, {capture: true});
		globalThis.__bbgmDisposeObserver = () => {
			meter.disconnect();
			changes?.disconnect();
			document.removeEventListener("click", listen, {capture: true});
		};
	}, name);
	const playButton = page.locator("#play-button:visible").first();
	const item = page.locator(".play-button-wrapper .dropdown-item:visible").filter({hasText: new RegExp(`^${name}(?! \\()`)}).first();
	const stopTrace = profile ? await startProfile(browser, join(root, variant, "build")) : undefined;
	let trace;
	try {
		await playButton.click();
		await item.click();
		await page.waitForFunction(() => globalThis.__bbgmBrowserPerf?.paint !== undefined, null, {timeout: action === "Until playoffs" ? 660_000 : action ? 330_000 : 90_000});
		if (fourWay && (action === "Until playoffs" || action === "Through playoffs")) {
			await page.evaluate(async () => {
				const tap = globalThis.__bbgmBrowserPerf;
				tap.replyPaint = tap.paint;
				await globalThis.__bbgmPerfToWorker("playMenu", "perfAwaitGameCompletion", undefined);
				await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
				tap.paint = performance.now();
			});
		}
	} finally {
		if (stopTrace) trace = await stopTrace();
	}
	const timing = await page.evaluate(() => {
		const tap = globalThis.__bbgmBrowserPerf;
		globalThis.__bbgmDisposeObserver?.();
		return {replyMs: tap.workerReturned - tap.click, scoreMs: tap.scoreMs,
			committedScoreMs: tap.committedScoreMs, pendingScoreMs: tap.pendingScoreMs,
			replyFrameMs: tap.replyPaint === undefined ? undefined : tap.replyPaint - tap.click,
			frameMs: tap.paint - tap.click, longTasks: tap.longTasks.filter(t => t.startTime >= tap.click && t.startTime <= tap.paint)};
	});
	if (fourWay) {
		await playButton.waitFor();
		assert.equal(await call(page, "perfGameLock"), false, "simulator still holds the game lock after UI reply");
	} else {
		await playButton.click();
		await item.waitFor();
		await playButton.click();
	}
	for (let i = 0; app.events.length === records && i < 100; i++) await wait(30);
	assert.equal(app.events.length, records + 1, "expected one instrumented worker response");
	const worker = app.events.at(-1);
	if (!worker.success || !(worker.stages.GameSim?.calls > 0)) {
		const progress = await call(page, "perfProgress");
		throw new Error(`advancement produced no games: ${JSON.stringify({progress, stages: Object.keys(worker.stages), schedule: before.scheduleStart[0]})}`);
	}
	const payloadSample = mode === "payload-full" || mode === "payload-control";
	const fullState = detail || storage || payloadSample || verifyHistory || mode === "worker-restarted" || mode === "continuous";
	let consolidation;
	if (retainedJournal(variant) && fullState) {
		const pending = await snapshot(session, false);
		if (pending.playerJournalEntries > 0) {
			const start = performance.now();
			await call(page, "perfFlush");
			consolidation = {journalDays: pending.playerJournalEntries, ms: performance.now() - start};
		}
	}
	const after = await snapshot(session, fullState, payloadSample);
	if (dumpRoot && fullState) await dumpStores(session, join(dumpRoot, variant, `${checkpoint}-${mode}-${repetition}`));
	const games = worker.stages.GameSim.calls;
	if (fourWay) {
		assert.equal(after.season, before.season, "play command changed the measured season");
		assert.equal(after.seasonGames - before.seasonGames, games, "durable current-season game count did not match simulation");
	} else {
		assert.equal(after.games - before.games, games, "durable game count did not match simulation");
	}
	const headlines = await page.evaluate(() => globalThis.__bbgmPerfHeadlines);
	const row = {checkpoint, variant, mode, repetition, storage, week, action, before, after, timing, worker, games,
		dayCalls: worker.stages.writePlayerStats?.calls, importMs: session.importMs, trace, consolidation,
		headlines: headlines && {visibleCount: headlines.length, hash: sha(JSON.stringify(headlines))}};
	result.samples.push(row);
	await save();
	console.log(`Sample ${checkpoint} ${variant} ${mode} ${repetition}: ${games} games in ${timing.replyMs.toFixed(1)} ms`);
	return row;
}

async function measurePayload(label, path, variant, season) {
	const modes = ["payload-full", "payload-control"];
	const sessions = new Map();
	const servers = [];
	try {
		for (const mode of modes) {
			const app = await serve(variant);
			servers.push(app);
			sessions.set(mode, await importLeague(app, path));
		}
		const fullStart = await snapshot(sessions.get("payload-full"), true);
		const controlStart = await snapshot(sessions.get("payload-control"), true);
		const hashes = ({stores}) => Object.fromEntries(Object.entries(stores).map(([name, store]) => [name, store.hash]));
		assert.deepEqual(hashes(fullStart), hashes(controlStart), "paired imports did not start from identical durable state");

		// The two worker caches retain the complete players. Interleave only
		// the browser operations so each phase of the run sees both workloads.
		for (let repetition = 0; repetition <= payloadTimingPairs; repetition++) {
			const order = repetition % 2 === 0 ? modes : [...modes].reverse();
			const rows = new Map();
			const storage = repetition === payloadTimingPairs;
			for (const mode of order) {
				const session = sessions.get(mode);
				await session.page.bringToFront();
				rows.set(mode, await operate(session, {checkpoint: label, variant, mode, repetition,
					seed: 271811 + repetition, storage, historySeason: mode === "payload-control" ? season : undefined}));
			}
			const full = rows.get("payload-full");
			const control = rows.get("payload-control");
			const otherStoreDifferences = Object.keys(full.after.stores).filter(name =>
				name !== "players" && full.after.stores[name].hash !== control.after.stores[name]?.hash);
			const pair = {variant, checkpoint: label, repetition, first: order[0], storage, games: full.games,
				initialWorkloadMatches: JSON.stringify(full.before) === JSON.stringify(control.before),
				currentPlayersMatch: full.after.stores.players.currentStatsHash === control.after.stores.players.currentStatsHash,
				otherStoreDifferences, sameRngDraws: full.worker.draws === control.worker.draws,
				replyMs: [full.timing.replyMs, control.timing.replyMs],
				commitWaitMs: [full.worker.stages.idbCommitWait?.ms, control.worker.stages.idbCommitWait?.ms],
				playerPutBytes: [full.worker.stages["idb.players.put.jsonBytes"]?.calls, control.worker.stages["idb.players.put.jsonBytes"]?.calls]};
			result.payloadPairs.push(pair);
			await save();
			assert(pair.initialWorkloadMatches && pair.currentPlayersMatch && pair.sameRngDraws &&
				full.games === control.games && otherStoreDifferences.length === 0,
				"payload control changed the simulated day or durable state outside the projected history");
		}
	} finally {
		for (const session of sessions.values()) await session.context.close();
		for (const app of servers) app.close();
	}
}

async function exportCheckpoint(session, label, variant, useOriginal = false) {
	const {app, page} = session;
	const state = await call(page, "perfState");
	await call(page, "perfFlush");
	const data = await snapshot(session, true);
	const path = useOriginal ? fixture : join(checkpointRoot, `${label}.json.gz`);
	if (!useOriginal) {
		app.checkpointPath = path;
		await page.evaluate((list) => globalThis.__bbgmPerfExport(list), stores);
		app.checkpointPath = undefined;
	}
	const gzip = await readFile(path);
	result.checkpoints.push({label, variant, state, data, rendererHeap: await metrics(session), workerHeap: await workerHeap(app.origin),
		sha256: sha(gzip), gzipBytes: gzip.length});
	await save();
	console.log(`Checkpoint ${label}: season ${state.season} phase ${state.phase}, ${state.gameDays} scheduled days, ${state.calibratedPlayers} shooting profiles`);
	return path;
}

async function nextPreseason(session, season) {
	const started = performance.now();
	const original = await call(session.page, "perfProgress");
	await call(session.page, "perfAuto", {season, phase: 0});
	let current;
	let idlePolls = 0;
	let exercisedOptions = 0;
	for (const deadline = Date.now() + 600_000; Date.now() < deadline;) {
		await wait(1250);
		current = await call(session.page, "perfProgress");
		if (current.autoError) throw new Error(current.autoError);
		if (!current.auto && !current.phaseBusy && current.cacheStatus === "full") {
			idlePolls++;
			if (current.phase === 7 && idlePolls === 2 && exercisedOptions === 0) {
				exercisedOptions = await call(session.page, "perfExerciseTeamOptions");
				if (exercisedOptions > 0) {
					console.log(`Resolved ${exercisedOptions} pending team options through the normal action`);
					await call(session.page, "perfAuto", {season, phase: 0});
					idlePolls = 0;
				}
			}
			if (current.season === season && current.phase === 0) {
				const durable = await snapshot(session, false);
				if (durable.season === season && durable.phase === 0) break;
			}
			if (idlePolls >= 12) break;
		}
	}
	assert(current?.season === season && current.phase === 0 && !current.auto && !current.phaseBusy && current.cacheStatus === "full",
		`expected ready preseason ${season}, got ${JSON.stringify(current)}`);
	await call(session.page, "perfFlush");
	result.transitions.push({name: "natural-autoplay", from: original, to: current,
		exercisedOptions, elapsedMs: performance.now() - started});
	await save();
}

async function reachRegular(session) {
	const started = performance.now();
	await call(session.page, "untilRegularSeason");
	const roster = await call(session.page, "perfPrepareOpening");
	await call(session.page, "perfFlush");
	const progress = await call(session.page, "perfProgress");
	assert.equal(progress.phase, 1);
	result.transitions.push({name: "native-opening-day", to: progress, roster, elapsedMs: performance.now() - started});
}

async function measureCheckpoint(label, path, generation, generator, index, compareOnly = false) {
	const seed = 212979 + 137 * index;
	const archivedStores = compareOnly || !runRestarts || pilot || holdout ? undefined : await generation.context.storageState({indexedDB: true});
	const continuing = compareOnly ? undefined : await operate(generation, {checkpoint: label, variant: generator, mode: "continuous", repetition: 0, seed});
	if (archivedStores && continuing) {
		const restarted = await restartFromNativeStores(generation, archivedStores);
		try {
			const before = await snapshot(restarted, true);
			const original = result.checkpoints.find(row => row.label === label).data;
			const beforeDifferences = Object.keys(original.stores).filter(name => original.stores[name].hash !== before.stores[name]?.hash);
			const sample = await operate(restarted, {checkpoint: label, variant: generator, mode: "worker-restarted", repetition: 0, seed});
			const afterDifferences = Object.keys(continuing.after.stores).filter(name => continuing.after.stores[name].hash !== sample.after.stores[name]?.hash);
			result.restartPairs.push({label, beforeDifferences, afterDifferences,
				drawDifference: continuing.worker.draws - sample.worker.draws,
				continuousMs: continuing.timing.replyMs, restartedMs: sample.timing.replyMs});
		} finally {
			await restarted.context.close();
		}
	}
	const rotated = index % variants.length;
	for (const variant of [...variants.slice(rotated), ...variants.slice(0, rotated)]) {
		const app = await serve(variant);
		let session;
		try {
			session = await importLeague(app, path);
			const pre = await snapshot(session, false);
			const original = result.checkpoints.find(row => row.label === label).data;
			assert.deepEqual(pre, {season: original.season, phase: original.phase,
				games: original.games, scheduleStart: original.scheduleStart}, "checkpoint import changed the measured workload");
			if (variant === "official" && pre.phase === 1) {
				const roster = await call(session.page, "perfPrepareOpening");
				if (roster.rosterRepaired) {
					await call(session.page, "perfFlush");
					result.transitions.push({name: "official-own-roster-limits", variant, checkpoint: label, roster});
				}
			}
			for (let repetition = 0; repetition < repeats; repetition++) {
				if (repetition === 1) {
					await session.page.goto(`${app.origin}/l/${session.lid}/roster`);
					await session.page.locator("#play-button:visible").first().waitFor();
					await session.page.goto(`${app.origin}/l/${session.lid}`);
					await session.page.locator("#play-button:visible").first().waitFor();
				}
				await operate(session, {checkpoint: label, variant, mode: repetition ? "warm" : "cold-import", repetition, seed: seed + repetition});
			}
			if (!pilot && !holdout) {
				await operate(session, {checkpoint: label, variant, mode: "continuous-week", repetition: repeats, seed: seed + repeats, week: true});
			}
			if (!pilot) {
				await operate(session, {checkpoint: label, variant, mode: "storage-ledger", repetition: repeats + 1, seed: seed + repeats + 1, storage: true});
				if (traces && variant === generator && (index === 0 || index === 4)) {
					await operate(session, {checkpoint: label, variant, mode: "profile", repetition: repeats + 2, seed: seed + repeats + 2, profile: true});
				}
			}
			if (verifyNews && variant.endsWith("-optimized")) {
				const checks = await call(session.page, "perfVerifyNews");
				result.newsChecks.push({checkpoint: label, variant, ...checks});
				assert(Object.values(checks).every(Boolean), "dashboard headlines diverged from their baseline");
			}
		} catch (error) {
			const failure = {checkpoint: label, variant, error: String(error).split("\n")[0], pageErrors: session?.pageErrors};
			result.errors.push(failure);
			console.error(JSON.stringify(failure));
			await save();
		} finally {
			result.phaseReceipts.push({variant, checkpoint: label, phases: app.phases});
			await session?.context.close();
			app.close();
		}
	}
}

async function compareHistory(label, path) {
	assert.equal(variants.length, 2);
	const sessions = [];
	const apps = [];
	const hashes = ({stores}) => Object.fromEntries(Object.entries(stores).map(([name, store]) => [name, store.hash]));
	try {
		for (const variant of variants) {
			const variantApp = await serve(variant);
			apps.push(variantApp);
			sessions.push(await importLeague(variantApp, path));
		}
		const begins = await Promise.all(sessions.map(session => snapshot(session, true)));
		assert.deepEqual(hashes(begins[0]), hashes(begins[1]), "same initial logical stores");
		for (let repetition = 0; repetition < 7; repetition++) {
			const week = repetition === 4 || repetition === 5;
			const storage = repetition === 6;
			const order = repetition % 2 === 0 ? [0, 1] : [1, 0];
			const pairRows = [];
			const mode = week ? "week" : repetition === 0 ? "cold-import" : storage ? "storage-ledger" : "warm";
			for (const index of order) {
				const session = sessions[index];
				await session.page.bringToFront();
				pairRows[index] = await operate(session, {checkpoint: label, variant: variants[index], mode,
					repetition, seed: 277401 + repetition, storage, week});
			}
			assert.deepEqual(pairRows[0].before, pairRows[1].before, "equal schedule before starting");
			assert.equal(pairRows[0].games, pairRows[1].games, "same actual games");
			assert.equal(pairRows[0].worker.draws, pairRows[1].worker.draws, "same random draws");
			assert.deepEqual(hashes(pairRows[0].after), hashes(pairRows[1].after), "complete logical end state, including historical stats");
			const candidatePlayers = pairRows[1].after.stores.players;
			assert(candidatePlayers.compactRows > 0, "candidate must have committed compact records");
			result.historyPairs.push({label, repetition, mode, order: order.map(i => variants[i]),
				games: pairRows[0].games, rngDraws: pairRows[0].worker.draws, exactStores: true,
				frameMs: pairRows.map(r => r.timing.frameMs), replyMs: pairRows.map(r => r.timing.replyMs),
				scoreMs: pairRows.map(r => r.timing.scoreMs), commitWaitMs: pairRows.map(r => r.worker.stages.idbCommitWait?.ms),
				encodingMs: pairRows.map(r => r.worker.stages.historyEncoding?.ms),
				compactRows: candidatePlayers.compactRows, compactBytes: candidatePlayers.compactBytes});
			await save();
			if (repetition === 0) {
				for (let i = 0; i < sessions.length; i++) {
					const session = sessions[i];
					const tab = await session.context.newPage();
					const start = performance.now();
					try {
						await tab.goto(`${session.app.origin}/l/${session.lid}`);
						await tab.locator("#play-button:visible").first().waitFor();
						assert.deepEqual(hashes(await snapshot({...session, page: tab}, true)), hashes(pairRows[i].after));
					} finally {
						await tab.close();
					}
					await session.page.reload();
					await session.page.locator("#play-button:visible").first().waitFor();
					assert.deepEqual(hashes(await snapshot(session, true)), hashes(pairRows[i].after));
					result.recoveryChecks.push({label, variant: variants[i], refresh: true, secondTab: true, elapsedMs: performance.now() - start});
				}
			}
		}
		const outputs = [];
		for (let i = 0; i < sessions.length; i++) {
			const exported = await exportCheckpoint(sessions[i], label + "-export-" + variants[i], variants[i]);
			outputs.push(JSON.parse(gunzipSync(await readFile(exported))));
		}
		assert(outputs[0].players.some(p => p.stats.some(row => row.season < startSeason)), "exports need genuine historical rows");
		assert.deepEqual(outputs[0], outputs[1], "export format and contents must match");
		assert(!outputs[1].players.some(p => Object.hasOwn(p, "playerStatsHistoryV1")));
		result.recoveryChecks.push({label, portableExport: true, version: outputs[1].version});
		await save();
	} finally {
		for (const session of sessions) await session.context.close();
		for (const variantApp of apps) variantApp.close();
	}
}

async function measureFourWay(openingPath) {
	const source = JSON.parse(gunzipSync(await readFile(openingPath)));
	const season = source.gameAttributes.season;
	assert(Number.isInteger(season), "scalar opening season");
	const syntheticPath = join(checkpointRoot, "extended-opening.json.gz");
	let addedHistoryRows = 0;
	for (const p of source.players) {
		const old = p.stats.filter(row => row.season < season);
		const extra = old.map(row => ({...row, season: row.season - 30}));
		addedHistoryRows += extra.length;
		p.stats = [...extra, ...p.stats];
	}
	assert(addedHistoryRows > 0, "artificial history must extend the save");
	const syntheticGzip = gzipSync(JSON.stringify(source));
	await writeFile(syntheticPath, syntheticGzip);
	const workloads = [
		{label: "real", path: openingPath, sha256: sha(await readFile(openingPath)), addedHistoryRows: 0},
		{label: "extended", path: syntheticPath, sha256: sha(syntheticGzip), addedHistoryRows},
	];
	if (sizeFilter) workloads.splice(0, workloads.length, ...workloads.filter(({label}) => sizeFilter.includes(label)));
	result.workloads.push(...workloads.map(({path, ...row}) => row));
	await save();

	for (const [i, mode] of fourWayModes.entries()) {
		for (const [j, workload] of workloads.entries()) {
			const start = (i + 2 * j) % variants.length;
			for (const variant of [...variants.slice(start), ...variants.slice(0, start)]) {
				const localApp = await serve(variant);
				let session;
				try {
					session = await importLeague(localApp, workload.path);
					assert.deepEqual(await call(session.page, "perfTournamentPolicy"), {spectator: true, stopOnInjury: false});
					const state = await call(session.page, "perfState");
					assert.equal(state.phase, 1, "sample must start in the regular season");
					if (variant.startsWith("growth-k-") || /^k(e|d)?\d/.test(variant) || /^m(0|g|k)/.test(variant)) assert(state.calibratedPlayers > 500, "Growth K profiles are inactive");
					const input = await snapshot(session, mode === "day" || mode === "season");
					result.workloads.push({label: workload.label, variant, mode, state, input});
					const regularGames = input.scheduledGames;
					assert(regularGames >= 1200, "expected a full league schedule");
					const checkpoint = workload.label;
					const seed = 23001 + i * 100;
					if (mode === "day") {
						for (let repetition = 0; repetition < 4; repetition++) {
							const storage = repetition === 3;
							const row = await operate(session, {checkpoint, variant, mode: storage ? "day-diagnostic" : "day",
								repetition, seed: seed + repetition, storage, detail: storage || detailAll,
								profile: parityProfile && storage && workload.label === "real"});
							assert.equal(row.dayCalls, 1, "one-day command did not simulate one game day");
						}
					} else if (mode === "season") {
						const regular = await operate(session, {checkpoint, variant, mode: "regular-season",
							repetition: 0, seed, action: "Until playoffs", detail: true, profile: profiled("regular-season", variant)});
						assert.equal(regular.games, regularGames + input.scheduledAllStarGames,
							"the regular-season command must exhaust the common schedule, including the All-Star game");
						assert.equal(regular.after.phase, 3, "regular season must finish at the playoffs");
						const playoff = await operate(session, {checkpoint, variant, mode: "playoffs",
							repetition: 0, seed: seed + 1, action: "Through playoffs", detail: true});
						assert(playoff.after.phase > 3, "full season must include the completed playoffs");
						result.seasonRuns.push({checkpoint, variant, regularGames: regular.games, playoffGames: playoff.games,
							simulationDays: regular.dayCalls + playoff.dayCalls,
							frameMs: regular.timing.frameMs + playoff.timing.frameMs});
						if (nextSeasonReplay && workload.label === "real") {
							try {
								const begin = performance.now();
								await nextPreseason(session, playoff.after.season + 1);
								await waitForTransactionReady(session.page);
								await reachRegular(session);
								const offseasonMs = performance.now() - begin;
								const next = await operate(session, {checkpoint, variant, mode: "next-season-week",
									repetition: 0, seed: seed + 2, action: "One week", detail: true});
								assert.equal(next.dayCalls, 7, "next-season continuation must cover seven days");
								result.seasonContinuations.push({variant, offseasonMs, nextSeason: next.after.season,
									games: next.games, frameMs: next.timing.frameMs, combinedMs: offseasonMs + next.timing.frameMs});
								if (nextSeasonFull) {
									const rest = await operate(session, {checkpoint, variant, mode: "next-regular-season",
										repetition: 0, seed: seed + 3, action: "Until playoffs", detail: true});
									assert.equal(rest.after.phase, 3, "next regular season must finish at the playoffs");
									const nextPlayoffs = await operate(session, {checkpoint, variant, mode: "next-playoffs",
										repetition: 0, seed: seed + 4, action: "Through playoffs", detail: true});
									assert(nextPlayoffs.after.phase > 3, "next season must include the completed playoffs");
								}
							} catch (error) {
								const failure = {checkpoint, variant, mode: "next-season-week", error: String(error).split("\n")[0]};
								result.errors.push(failure);
								console.error(JSON.stringify(failure));
							}
						}
					} else {
						const row = await operate(session, {checkpoint, variant, mode, repetition: 0, seed,
							action: mode === "week" ? "One week" : "One month", detail: parityRecovery || detailAll,
							profile: profiled(mode, variant)});
						assert.equal(row.dayCalls, mode === "week" ? 7 : 30, "native command was interrupted");
						if (parityProfile && mode === "week" && workload.label === "extended") {
							await operate(session, {
								checkpoint, variant, mode: "week-diagnostic", repetition: 1, seed: seed + 1,
								action: "One week", storage: true, detail: true,
							});
						}
					}
				} catch (error) {
					const failure = {checkpoint: workload.label, variant, mode, error: String(error).split("\n")[0]};
					result.errors.push(failure);
					console.error(JSON.stringify(failure));
					if (i === 0 && j === 0 && variant === "official") throw error;
				} finally {
					result.phaseReceipts.push({checkpoint: workload.label, variant, phases: localApp.phases});
					await session?.context.close();
					localApp.close();
					await save();
				}
			}
		}
	}
	if (parityRecovery) await measureParityRecovery(openingPath);
}

async function measureParityRecovery(path) {
	const extra = process.env.BBGM_LONG_RECOVERY_ONLY?.split(",") ?? [];
	const recoveryVariants = process.env.BBGM_LONG_RECOVERY_VARIANTS?.split(",")
		?? variants.filter(variant => variant !== "official");
	for (const variant of new Set([...recoveryVariants, ...extra])) {
		const actions = (parityProfile || nextSeasonReplay || process.env.BBGM_LONG_RECOVERY_FULL === "1") && (variant === "parity-candidate" || retainedJournal(variant))
			? ["worker-loss", "stop", "refresh-with-second-tab", "transaction-abort"]
			: ["worker-loss", "stop"];
		for (const action of actions) {
			const localApp = await serve(variant);
			let session;
			try {
				session = await importLeague(localApp, path);
				await call(session.page, "perfTournamentPolicy");
				await call(session.page, "perfSettings", {seed: 23133, storage: false});
				const protectedHistoryRows = protectHistoricalStats && retainedJournal(variant)
					? await call(session.page, "perfProtectHistoricalStats")
					: undefined;
				assert(protectedHistoryRows === undefined || protectedHistoryRows > 0, "no prior-season rows were protected");
				const before = await snapshot(session, false);
				await call(session.page, "perfSetDayGate", 3);
				await session.page.evaluate(() => {
					void globalThis.__bbgmPerfToWorker("playMenu", "perfAdvance", {days: 7}).then(
						() => { globalThis.__bbgmProbeResult = "done"; },
						error => { globalThis.__bbgmProbeResult = String(error); });
				});
				let gate;
				for (const deadline = performance.now() + 60_000; performance.now() < deadline;) {
					gate = await call(session.page, "perfReadDayGate");
					if (gate.paused) break;
					await wait(200);
				}
				assert(gate?.paused, "worker did not stop at the requested checkpoint");
				assert.equal(gate.completed, 3, "unexpected number of completed game days at the checkpoint");
				const paused = await snapshot(session, false);
				if (action === "stop") {
					await call(session.page, "stop");
					await call(session.page, "perfReleaseDayGate");
					await session.page.waitForFunction(() => globalThis.__bbgmProbeResult, null, {timeout: 45_000});
					assert.equal(await session.page.evaluate(() => globalThis.__bbgmProbeResult), "done");
				} else if (action === "transaction-abort") {
					await call(session.page, "perfAbortNextPlayerJournal");
					await call(session.page, "perfReleaseDayGate");
					await session.page.waitForFunction(() => globalThis.__bbgmProbeResult, null, {timeout: 45_000});
					assert.match(await session.page.evaluate(() => globalThis.__bbgmProbeResult), /Injected day-journal transaction abort/);
					assert.equal(await call(session.page, "perfGameLock"), false);
					assert.equal(await session.page.locator("[data-pending-game-score]").count(), 0);
					// A failed request must leave preceding days replayable just like worker loss.
					await call(session.page, "perfFlush");
				} else if (action === "refresh-with-second-tab") {
					const tab = await session.context.newPage();
					await tab.goto(session.page.url());
					await tab.locator("#play-button:visible").first().waitFor();
					assert.equal(await call(tab, "perfGameLock"), true, "second tab did not see the simulation lock");
					await session.page.reload();
					await session.page.locator("#play-button:visible").first().waitFor();
					assert.equal(await call(session.page, "perfGameLock"), true, "refresh dropped a live simulation lock");
					await call(tab, "stop");
					await call(tab, "perfReleaseDayGate");
					for (const deadline = performance.now() + 45_000; performance.now() < deadline;) {
						if (!(await call(tab, "perfGameLock"))) break;
						await wait(200);
					}
					if (await call(tab, "perfGameLock")) {
						const state = await call(tab, "perfPipelineState").catch(error => String(error));
						const progress = await call(tab, "perfProgress").catch(error => String(error));
						const result = await tab.evaluate(() => globalThis.__bbgmProbeResult ?? null).catch(() => null);
						throw new Error(`Stop did not release the simulation lock: ${JSON.stringify({state, progress, result, tabErrors: session.pageErrors})}`.slice(0, 1500));
					}
				} else {
					await call(session.page, "perfCloseWorker");
					await wait(250);
					await session.page.reload();
					await session.page.locator("#play-button:visible").first().waitFor();
					assert.equal((await call(session.page, "perfReadDayGate")).completed, 0, "worker was not replaced");
				}
				const after = await snapshot(session, true);
				const kept = after.seasonGames - before.seasonGames;
				if (variant === "combined-save" && action === "worker-loss") assert.equal(kept, 0);
				// Stop lets the day in progress finish; with pipelined commits that is the
				// day already in memory at the pause. Losses keep only the durable days.
				else {
					const stopped = action === "stop" || action === "refresh-with-second-tab";
					const expected = (stopped ? gate.inMemoryGames ?? gate.cachedGames : gate.cachedGames) - before.seasonGames;
					assert(kept > 0 && kept === expected,
						`durable opening snapshot did not retain exactly the expected days: kept ${kept}, expected ${expected}`);
				}
				const recovery = {variant, action, gate, before, paused, after, kept, protectedHistoryRows};
				if ((parityProfile || nextSeasonReplay) &&
					(variant === "parity-candidate" || retainedJournal(variant)) && action === "stop") {
					const archive = await exportCheckpoint(session, `parity-portable-recovery-${variant}`, variant);
					const contents = JSON.parse(gunzipSync(await readFile(archive)));
					assert.equal(contents.version, 70);
					assert(!Object.hasOwn(contents, "playerDayJournal"));
					assert(contents.players.every(player => !Object.hasOwn(player, "playerStatsHistoryV1")));
					const historyRows = contents.players.reduce((sum, player) => sum + player.stats.length, 0);
					assert.equal(historyRows, after.stores.players.playerHistory.stats);
					const imported = await importLeague(localApp, archive);
					try {
						const reopened = await snapshot(imported, true);
						assert.equal(reopened.seasonGames, after.seasonGames);
						assert.equal(reopened.stores.players.playerHistory.stats, historyRows);
						recovery.portable = {version: contents.version, historyRows, games: reopened.seasonGames};
					} finally {
						await imported.context.close();
					}
				}
				result.recoveryChecks.push(recovery);
			} catch (error) {
				const receipt = {variant, mode: action, error: String(error), actual: error.actual, expected: error.expected};
				result.errors.push(receipt);
				console.error(JSON.stringify(receipt));
			} finally {
				await session?.context.close();
				localApp.close();
				await save();
			}
		}
	}
	// Compare recovery only within one gameplay family: Growth K and Playground
	// legitimately produce different leagues from the same seed.
	const family = variant => variant.startsWith("growth-k") || /^k(e|d)?\d/.test(variant) || /^m(0|g|k)/.test(variant) ? "k" : "p";
	for (const action of ["worker-loss", "stop"]) for (const fam of ["p", "k"]) {
		const referenceVariant = (fam === "p"
			? ["playground-optimized", "parity-retained", "parity-hotspots", "playground-deep"]
			: ["growth-k-parity", "mke6"]).find(variant => recoveryVariants.includes(variant));
		const reference = result.recoveryChecks.find(row => row.variant === referenceVariant && row.action === action);
		if (!reference) continue;
		for (const entry of result.recoveryChecks.filter(row => row.action === action && row.kept === reference.kept && family(row.variant) === fam)) {
			entry.differentLogicalStores = Object.keys(reference.after.stores).filter(
				name => reference.after.stores[name].hash !== entry.after.stores[name]?.hash);
		}
	}
}

const generator = process.env.BBGM_LONG_GENERATOR ?? "growth-k";
const app = await serve(generator);
let generation;
const deferredChecks = [];
async function record(label, path, index) {
	if (latestPhasesOnly) {
		await operate(generation, {checkpoint: label, variant: generator, mode: "continuous", repetition: 0, seed: 212979 + 137 * index});
		if (index > 0) deferredChecks.push({label, path, index});
	} else {
		await measureCheckpoint(label, path, generation, generator, index);
	}
}
try {
	generation = await importLeague(app, fixture);
	if (fourWay) {
		await call(generation.page, "perfTournamentPolicy");
		if (attr("phase") !== 0) await nextPreseason(generation, startSeason + 1);
		await waitForTransactionReady(generation.page);
		await reachRegular(generation);
		const common = await exportCheckpoint(generation, "shared-regular-opening", generator);
		await generation.context.close();
		await measureFourWay(common);
		if (fourWayModes.includes("season")) {
			assert.equal(result.seasonRuns.length, (sizeFilter?.length ?? 2) * variants.length, "incomplete full-season matrix");
		}
		if (nextSeasonReplay) {
			assert.equal(result.seasonContinuations.length, variants.length, "incomplete next-season matrix");
		}
	} else if (holdout) {
		if (attr("phase") === 0) await reachRegular(generation);
		const checkpoint = await exportCheckpoint(generation, holdout, generator, attr("phase") !== 0);
		if (verifyHistory) {
			await generation.context.close();
			await compareHistory(holdout, checkpoint);
		} else if (payloadOnly) await generation.context.close();
		else await measureCheckpoint(holdout, checkpoint, generation, generator, 0);
		if (payloadProbe) {
			for (const variant of payloadOnly ? variants : ["playground", "growth-k"]) {
				await measurePayload(holdout, checkpoint, variant, startSeason);
			}
		}
	} else {
		let checkpoint = await exportCheckpoint(generation, "2021-late", generator, true);
		await record("2021-late", checkpoint, 0);
		await nextPreseason(generation, startSeason + 1);
		await reachRegular(generation);
		checkpoint = await exportCheckpoint(generation, "2022-early", generator);
		await record("2022-early", checkpoint, 1);
		if (!pilot) {
			for (const [index, label, remaining] of [[2, "2022-mid", 43], [3, "2022-late", 17]]) {
				let {gameDays} = await call(generation.page, "perfState");
				assert(gameDays > remaining);
				for (let attempt = 0; attempt < 6 && gameDays > remaining; attempt++) {
					await call(generation.page, "perfAdvance", {days: gameDays - remaining});
					const after = await call(generation.page, "perfState");
					assert(after.gameDays < gameDays, "native advance did not move toward the target checkpoint");
					gameDays = after.gameDays;
				}
				assert(gameDays <= remaining, "native advance did not reach the target checkpoint");
				checkpoint = await exportCheckpoint(generation, label, generator);
				await record(label, checkpoint, index);
			}
			await nextPreseason(generation, startSeason + 2);
			await reachRegular(generation);
			checkpoint = await exportCheckpoint(generation, "2023-early", generator);
			await record("2023-early", checkpoint, 4);
		}
		if (latestPhasesOnly) await generation.context.close();
		if (payloadProbe) {
			for (const variant of latestPhasesOnly ? ["growth-k"] : ["playground", "growth-k"]) {
				await measurePayload("2021-late", fixture, variant, startSeason);
			}
		}
		for (const {label, path, index} of deferredChecks.reverse()) {
			await measureCheckpoint(label, path, generation, generator, index, true);
		}
	}
	assert.equal(result.errors.length, 0, "one or more checkpoint comparisons failed");
} catch (error) {
	result.errors.push({stage: "generation", error: String(error).split("\n")[0], pageErrors: generation?.pageErrors});
	throw error;
} finally {
	result.phaseReceipts.push({variant: generator, checkpoint: "trajectory", phases: app.phases});
	await save();
	await generation?.context.close();
	app.close();
	await browser.close();
}
