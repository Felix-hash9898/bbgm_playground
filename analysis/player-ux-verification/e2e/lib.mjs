// Shared helpers for the player-UX browser scenarios. Run only in CI.
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

export const BASE = `http://127.0.0.1:${process.env.PORT ?? 3017}`;
export const OUT = process.env.OUT_DIR ?? "e2e-out";
mkdirSync(OUT, { recursive: true });

export const launch = async () => {
	const browser = await chromium.launch({ headless: true });
	const context = await browser.newContext({
		viewport: { width: 1400, height: 1000 },
		serviceWorkers: "block",
	});
	const page = await context.newPage();
	const errors = [];
	page.on("pageerror", (e) => {
		// The harness blocks service workers, so workbox's registration result
		// is undefined. Same on the base build; not part of the app under test.
		if (e.message === "Cannot read properties of undefined (reading 'waiting')") {
			console.log(`ignored (service workers blocked): ${e.message}`);
			return;
		}
		errors.push(e.message);
	});
	page.on("console", (m) => {
		if (m.type() === "error" && !m.text().includes("ServiceWorker")) {
			errors.push(m.text().slice(0, 300));
		}
	});
	return { browser, context, page, errors };
};

export const toWorker = (page, type, name, param) =>
	page.evaluate(
		([type, name, param]) => window.bbgm.toWorker(type, name, param),
		[type, name, param],
	);

/** Run code inside the worker (Danger Zone "worker console"); returns console.log output. */
export const w = (page, code) => toWorker(page, "main", "evalOnWorker", code);
export const wJson = async (page, expr) =>
	JSON.parse(await w(page, `console.log(JSON.stringify(await (async () => (${expr}))()))`));

export const createLeague = async (page) => {
	await page.goto(`${BASE}/new_league/random`);
	await page.getByRole("button", { name: "Create League" }).first().click();
	await page.waitForURL(/\/l\/\d+/, { timeout: 300000 });
	await page.waitForSelector("#play-button", { timeout: 120000 });
	return Number(page.url().match(/\/l\/(\d+)/)[1]);
};

export const waitIdle = (page, timeout = 600000) =>
	page.waitForFunction(
		() => window.bbgm.useLocal.getState().statusText === "Idle",
		null,
		{ timeout },
	);

export const clickPlay = async (page, label) => {
	await page.locator("#play-button").click();
	await page
		.locator(".dropdown-menu.show .dropdown-item", {
			hasText: new RegExp(`^${label}`),
		})
		.first()
		.click();
};

export const shot = (page, name) =>
	page.screenshot({ path: path.join(OUT, `${name}.png`), fullPage: false });

export const save = (name, data) =>
	writeFileSync(path.join(OUT, name), typeof data === "string" ? data : JSON.stringify(data, null, 2));

const failures = [];
export const check = (ok, message) => {
	console.log(`${ok ? "PASS" : "FAIL"} ${message}`);
	if (!ok) {
		failures.push(message);
	}
};
export const finish = (scenario) => {
	save(`${scenario}-result.json`, { failures });
	if (failures.length > 0) {
		console.log(`${scenario}: ${failures.length} check(s) failed`);
		process.exitCode = 1;
	} else {
		console.log(`${scenario}: all checks passed`);
	}
};

/** Record every distinct top bar / phase / status frame (rAF + mutations). */
export const startFrameRecorder = (page) =>
	page.evaluate(() => {
		window.__frames = [];
		const rec = () => {
			const bar = document.querySelector(".league-top-bar");
			const s = window.bbgm.useLocal.getState();
			const games = s.games;
			const upcoming = games.find((g) => g.teams[0].pts === undefined);
			const frame = {
				bar: bar ? bar.innerText.replace(/\s+/g, " ").slice(-90) : "<none>",
				deadlineShown: !!document.querySelector(
					".league-top-bar .score-box-deadline-small",
				),
				deadlineInState: games.some((g) => g.teams[0].tid === -3),
				upcomingTids: upcoming ? upcoming.teams.map((t) => t.tid) : null,
				phase: s.phase,
				status: s.statusText,
			};
			const key = JSON.stringify(frame);
			const last = window.__frames.at(-1);
			if (!last || last.key !== key) {
				window.__frames.push({ t: Math.round(performance.now()), key, ...frame });
			}
		};
		new MutationObserver(rec).observe(document.body, {
			subtree: true,
			childList: true,
			characterData: true,
		});
		const raf = () => {
			rec();
			requestAnimationFrame(raf);
		};
		raf();
	});

export const getFrames = (page) =>
	page.evaluate(() => window.__frames.map(({ key, ...f }) => f));

export const markFrame = (page, mark) =>
	page.evaluate((mark) => window.__frames.push({ mark }), mark);

/**
 * Poll worker code from Node until `ok(output)` holds. (page.waitForFunction
 * does not await an async predicate: its promise counts as truthy.)
 */
export const pollWorker = async (page, code, ok, timeout = 30000) => {
	const end = Date.now() + timeout;
	let out;
	while (Date.now() < end) {
		out = String(await w(page, code)).trim();
		if (ok(out)) {
			return out;
		}
		await new Promise((resolve) => setTimeout(resolve, 500));
	}
	throw new Error(`pollWorker timed out; last output: ${out}`);
};

/**
 * Wait for the app's autosave (every 4 s) to write the cache. A full page
 * load starts a new worker that reads IndexedDB, so anything not saved yet
 * would be lost, exactly as when a user closes the tab right after a change.
 */
export const waitSaved = (page) =>
	pollWorker(
		page,
		"console.log(String(bbgm.idb.cache._dirty))",
		(out) => out === "false",
	);

/** Full page load after the current changes are saved. */
export const goto = async (page, url) => {
	await waitSaved(page);
	await page.goto(url);
};

/** Wait until no game simulation or phase change is running (any phase). */
export const waitNotBusy = (page, timeout = 600000) =>
	pollWorker(
		page,
		`console.log(String(!bbgm.lock.get("gameSim") && !bbgm.lock.get("newPhase")))`,
		(out) => out === "true",
		timeout,
	);
