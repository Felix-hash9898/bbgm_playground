// Real Chromium smoke test for the Growth K integration. CI only.
//
// Phase A serves the build WITHOUT Growth on a fixed origin, creates leagues in a persistent browser profile and
// plays one of them into the regular season. Phase B then serves the build WITH Growth on the SAME origin and the
// SAME profile, so the leagues from phase A are genuine old saves (same IndexedDB, same league database) opened by
// the new code, exactly as a user who upgrades would. Phase B then plays them, reloads, and creates new leagues.
import { createRequire } from "node:module";
import { strict as assert } from "node:assert";
import http from "node:http";
import { createReadStream, existsSync, mkdirSync, statSync, writeFileSync } from "node:fs";
import { extname, join, resolve } from "node:path";

const require = createRequire(resolve("package.json"));
const { chromium } = require("playwright");

const BASE_DIR = resolve(process.env.SMOKE_BASE_DIR ?? "");
const NEW_DIR = resolve(process.env.SMOKE_NEW_DIR ?? "");
const PROFILE = resolve(process.env.SMOKE_PROFILE ?? "smoke-profile");
const OUT = resolve(process.env.SMOKE_OUT ?? "smoke-out");
const PORT = Number(process.env.SMOKE_PORT ?? 8765);
const origin = `http://localhost:${PORT}`;
mkdirSync(OUT, { recursive: true });

const mime = {
	".css": "text/css",
	".html": "text/html",
	".ico": "image/x-icon",
	".jpeg": "image/jpeg",
	".jpg": "image/jpeg",
	".js": "text/javascript",
	".json": "application/json",
	".map": "application/json",
	".png": "image/png",
	".svg": "image/svg+xml",
	".webmanifest": "application/manifest+json",
	".woff": "font/woff",
	".woff2": "font/woff2",
};

function serve(dir) {
	const root = resolve(dir);
	const server = http.createServer((req, res) => {
		const url = new URL(req.url, origin);
		const rel = decodeURIComponent(url.pathname).replace(/^\/+/, "");
		let file = resolve(root, rel);
		res.setHeader("Cache-Control", "no-cache");
		if (!file.startsWith(root)) {
			res.writeHead(403).end("Forbidden");
			return;
		}
		if (rel === "" || !existsSync(file) || !statSync(file).isFile()) {
			if (rel !== "" && extname(rel) !== "") {
				res.writeHead(404).end("404 Not Found");
				return;
			}
			file = join(root, "index.html");
		}
		res.writeHead(200, { "Content-Type": mime[extname(file)] ?? "application/octet-stream" });
		createReadStream(file).pipe(res);
	});
	return new Promise((ok) => server.listen(PORT, "127.0.0.1", () => ok(server)));
}

const errors = [];
const ignoredServiceWorkerErrors = {};
async function openBrowser(label) {
	const context = await chromium.launchPersistentContext(PROFILE, {
		headless: true,
		serviceWorkers: "block",
	});
	await context.route("**/*", (route) =>
		route.request().url().startsWith(origin + "/") ? route.continue() : route.abort(),
	);
	const page = context.pages()[0] ?? (await context.newPage());
	page.on("pageerror", (error) => {
		// Service workers are blocked in this test so the two builds cannot serve each other's cached files. The app's
		// update check then finds no registration and throws this exact error. It happens in the old build too.
		if (String(error).includes("reading 'waiting'")) {
			ignoredServiceWorkerErrors[label] = (ignoredServiceWorkerErrors[label] ?? 0) + 1;
			return;
		}
		errors.push(`[${label}] ${error}`);
	});
	page.on("console", (message) => {
		if (message.type() === "error" && message.text().startsWith("Error from worker")) {
			errors.push(`[${label}] ${message.text()}`);
		}
	});
	page.setDefaultTimeout(120_000);
	return { context, page };
}

async function read(page, lid) {
	return page.evaluate(async (lid) => {
		const db = await new Promise((resolve, reject) => {
			const request = indexedDB.open(`league${lid}`);
			request.onsuccess = () => resolve(request.result);
			request.onerror = () => reject(request.error);
		});
		try {
			const tx = db.transaction(["gameAttributes", "players", "games"], "readonly");
			const result = (request) =>
				new Promise((resolve, reject) => {
					request.onsuccess = () => resolve(request.result);
					request.onerror = () => reject(request.error);
				});
			const [phase, season, calibration, players, games] = await Promise.all([
				result(tx.objectStore("gameAttributes").get("phase")),
				result(tx.objectStore("gameAttributes").get("season")),
				result(tx.objectStore("gameAttributes").get("basketballOffenseCalibration")),
				result(tx.objectStore("players").getAll()),
				result(tx.objectStore("games").count()),
			]);
			const active = players.filter((p) => p.tid >= 0);
			// A fingerprint of every player's latest ratings, to prove opening an old league changes nothing.
			let hash = 2166136261;
			for (const text of players
				.map((p) => {
					const r = p.ratings.at(-1);
					return `${p.pid}:${p.tid}:${r.ovr}:${r.pot}:${r.hgt}:${r.tp}:${r.spd}`;
				})
				.sort()) {
				for (let i = 0; i < text.length; i++) {
					hash = Math.imul(hash ^ text.charCodeAt(i), 16777619) >>> 0;
				}
			}
			return {
				phase: phase.value,
				season: season.value,
				calibration: calibration?.value ?? null,
				games,
				players: players.length,
				active: active.length,
				fingerprint: hash.toString(16),
				profiles: active.filter((p) => p.basketballOffense?.season === season.value).length,
				finishing: active.filter((p) => p.basketballFinishing).length,
				choicePlayers: active.filter((p) =>
					p.stats.some((s) => s.season === season.value && s.chN > 0),
				).length,
			};
		} finally {
			db.close();
		}
	}, lid);
}

async function until(page, lid, predicate, what) {
	let state;
	for (let i = 0; i < 480; i++) {
		state = await read(page, lid).catch(() => undefined);
		if (state && predicate(state)) {
			return state;
		}
		await new Promise((resolve) => setTimeout(resolve, 250));
	}
	throw new Error(`Timed out waiting for ${what} in league ${lid}: ${JSON.stringify(state)}`);
}

// Wait until the browser has written everything it is going to write, so a read is a real on-disk state.
async function settled(page, lid) {
	let previous = JSON.stringify(await read(page, lid));
	for (let i = 0; i < 40; i++) {
		await new Promise((resolve) => setTimeout(resolve, 1500));
		const now = JSON.stringify(await read(page, lid));
		if (now === previous) {
			return JSON.parse(now);
		}
		previous = now;
	}
	throw new Error(`League ${lid} never settled`);
}

async function leagueId(page) {
	await page.waitForURL(/\/l\/\d+/);
	return Number(new URL(page.url()).pathname.split("/")[2]);
}

async function create(page, kind) {
	await page.goto(`${origin}/new_league/${kind}`);
	if (kind === "real") {
		const select = page
			.locator("select")
			.filter({ has: page.locator("option", { hasText: /^2024$/ }) })
			.first();
		await select.selectOption({ label: "2024" });
	}
	await page.getByRole("button", { name: /^Create League/ }).click();
	return leagueId(page);
}

async function play(page, option) {
	await page.locator("#play-button:visible").first().click();
	await page
		.locator(".play-button-wrapper .dropdown-item:visible")
		.filter({ hasText: option })
		.first()
		.click();
}

async function openLeague(page, lid) {
	await page.goto(`${origin}/l/${lid}`);
	await page.waitForFunction(() => document.body.innerText.includes("Dashboard"));
}

const receipt = { origin };
let server;
try {
	// ---------------- Phase A: the old code ----------------
	server = await serve(BASE_DIR);
	let { context, page } = await openBrowser("old build");
	await page.goto(origin);
	await page.waitForFunction(() => document.body.innerText.length > 100);

	const preseasonLid = await create(page, "real");
	receipt.oldPreseason = await settled(page, preseasonLid);
	assert.equal(receipt.oldPreseason.phase, 0, "the first old league should be in the preseason");
	assert.equal(receipt.oldPreseason.profiles, 0, "the old build has no offense identities");

	const midLid = await create(page, "random");
	await play(page, /^Until regular season/);
	await until(page, midLid, (s) => s.phase === 1, "the old league to reach the regular season");
	const beforeDay = await read(page, midLid);
	await play(page, /^One day(?! \()/);
	await until(page, midLid, (s) => s.games > beforeDay.games, "a played day in the old league");
	receipt.oldMidSeason = await settled(page, midLid);
	assert.equal(receipt.oldMidSeason.phase, 1);
	assert(receipt.oldMidSeason.games > 0);
	await page.screenshot({ path: join(OUT, "phase-a-old-build.png") });
	await context.close();
	await new Promise((resolve) => server.close(resolve));

	// ---------------- Phase B: the new code on the same browser profile ----------------
	server = await serve(NEW_DIR);
	({ context, page } = await openBrowser("new build"));
	await page.goto(origin);
	await page.waitForFunction(() => document.body.innerText.length > 100);

	// 1. Old league in the preseason: opens unchanged, then the new code takes over at the start of the season.
	await openLeague(page, preseasonLid);
	const openedPre = await read(page, preseasonLid);
	for (const key of ["phase", "season", "games", "players", "active", "fingerprint"]) {
		assert.deepEqual(openedPre[key], receipt.oldPreseason[key], `opening changed ${key}`);
	}
	assert.equal(openedPre.calibration, null);
	assert.equal(openedPre.profiles, 0);
	await play(page, /^Until regular season/);
	receipt.legacyPreseasonStarted = await until(
		page,
		preseasonLid,
		(s) => s.phase === 1 && s.profiles > 0 && s.calibration?.season === s.season,
		"the old preseason league to start its season with Growth",
	);
	const beforeLegacyDay = await read(page, preseasonLid);
	await play(page, /^One day(?! \()/);
	await until(
		page,
		preseasonLid,
		(s) => s.games > beforeLegacyDay.games && s.choicePlayers > 0,
		"a played day in the upgraded league",
	);
	receipt.legacyPreseasonPlayed = await settled(page, preseasonLid);

	// 2. Old league in the middle of the season: opens unchanged and keeps playing.
	await openLeague(page, midLid);
	const openedMid = await read(page, midLid);
	for (const key of ["phase", "season", "games", "players", "active", "fingerprint"]) {
		assert.deepEqual(openedMid[key], receipt.oldMidSeason[key], `opening changed ${key}`);
	}
	await play(page, /^One day(?! \()/);
	await until(page, midLid, (s) => s.games > openedMid.games, "a played day in the upgraded mid-season league");
	receipt.legacyMidPlayed = await settled(page, midLid);

	// 3. Refresh and reload: the page comes back and nothing on disk changes.
	await page.reload();
	await page.waitForFunction(() => document.body.innerText.includes("Dashboard"));
	assert.deepEqual(await read(page, midLid), receipt.legacyMidPlayed, "a reload changed the league");
	await page.goto(`${origin}/l/${midLid}/roster`);
	await page.waitForFunction(() => document.body.innerText.includes("Roster"));
	await page.reload();
	await page.waitForFunction(() => document.body.innerText.includes("Roster"));
	assert.deepEqual(await read(page, midLid), receipt.legacyMidPlayed, "a roster reload changed the league");

	// 4. Brand new leagues on the new build.
	for (const kind of ["real", "random"]) {
		const lid = await create(page, kind);
		const before = await read(page, lid);
		if (before.phase === 0) {
			await play(page, /^Until regular season/);
		}
		await until(
			page,
			lid,
			(s) => s.phase === 1 && s.profiles > 0 && s.calibration?.season === s.season,
			`a new ${kind} league to reach the regular season`,
		);
		await play(page, /^One day(?! \()/);
		receipt[`new_${kind}`] = await until(
			page,
			lid,
			(s) => s.games > 0 && s.choicePlayers > 0,
			`a played day in a new ${kind} league`,
		);
		if (kind === "real") {
			assert(receipt.new_real.finishing > 150, "real opening should carry finishing identities");
		}
		await page.reload();
		await page.waitForFunction(() => document.body.innerText.includes("Dashboard"));
	}
	await page.screenshot({ path: join(OUT, "phase-b-new-build.png") });
	await context.close();
	await new Promise((resolve) => server.close(resolve));
	server = undefined;

	receipt.errors = errors;
	receipt.ignoredServiceWorkerErrors = ignoredServiceWorkerErrors;
	assert(errors.length === 0, errors.join("\n"));
	writeFileSync(join(OUT, "smoke-receipt.json"), JSON.stringify(receipt, null, 2));
	console.log(JSON.stringify(receipt, null, 2));
} catch (error) {
	receipt.errors = errors;
	receipt.failure = String(error?.stack ?? error);
	writeFileSync(join(OUT, "smoke-receipt.json"), JSON.stringify(receipt, null, 2));
	console.error(receipt.failure);
	console.error(JSON.stringify(receipt, null, 2));
	process.exitCode = 1;
} finally {
	server?.close();
	// A failed run can leave a browser open; end the process explicitly so the job finishes.
	process.exit(process.exitCode ?? 0);
}
