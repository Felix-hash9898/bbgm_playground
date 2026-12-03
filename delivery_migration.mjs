// Save migration and rollback check for the delivery build, on ordinary
// (uninstrumented) production builds served from ONE origin, so the delivery
// build opens the very IndexedDB database that main wrote.
//
// usage: node delivery_migration.mjs <root with m0u/ and mkvu/ builds> <league.json.gz> <output dir>
//
// 1. main: import the league, play one week, export (E1 main).
// 2. delivery: open the same league (70 -> 72 upgrade), export at once (E1 delivery) = E1 main.
// 3. delivery: play one week, export in the same session (E2 live), reload, export (E2 reopened) = E2 live.
// 4. main: opening the upgraded league is refused and changes nothing on disk.
// 5. main: import E2 and export it again; the difference is what any import adds (control:
//    the same round trip of E1 on main). Then play a day on the imported league.
// 6. delivery: the upgraded league still opens and exports E2 unchanged.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { extname, join, resolve } from "node:path";
import { gunzipSync } from "node:zlib";

const [rootArg, fixture, output] = process.argv.slice(2);
const root = resolve(rootArg);
const MAIN = "m0u";
const DELIVERY = "mkvu";
const { chromium } = createRequire(join(root, MAIN, "package.json"))("playwright");
await mkdir(output, {recursive: true});

const file = JSON.parse(gunzipSync(await readFile(fixture)));
const attr = (key) => {
	const value = file.gameAttributes[key];
	return Array.isArray(value) ? value.at(-1)?.value : value;
};
const userTid = attr("userTid");
const sha = (value) => createHash("sha256").update(value).digest("hex");
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const result = {steps: [], checks: [], errors: []};
const save = () => writeFile(join(output, "migration.json"), JSON.stringify(result, null, 2));
const step = async (name, data) => {
	result.steps.push({name, at: new Date().toISOString(), ...data});
	console.log(`${name}: ${JSON.stringify(data)}`);
	await save();
};
const check = async (name, ok, detail) => {
	result.checks.push({name, ok, detail});
	console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail === undefined ? "" : " " + JSON.stringify(detail).slice(0, 800)}`);
	await save();
};

// One server, one origin; which build it serves is switched between steps.
let current = MAIN;
const types = new Map([[".html", "text/html"], [".js", "text/javascript"], [".css", "text/css"],
	[".json", "application/json"], [".svg", "image/svg+xml"], [".png", "image/png"], [".wasm", "application/wasm"]]);
const server = createServer(async (req, res) => {
	try {
		const path = new URL(req.url, "http://127.0.0.1").pathname;
		const asset = !extname(path) ? "/index.html" : path;
		const body = await readFile(join(root, current, "build", asset));
		res.writeHead(200, {"Content-Type": types.get(extname(asset)) ?? "application/octet-stream", "Cache-Control": "no-store"}).end(body);
	} catch {
		res.writeHead(404).end();
	}
});
await new Promise((bound) => server.listen(0, "127.0.0.1", bound));
const origin = `http://127.0.0.1:${server.address().port}`;

const browser = await chromium.launch({headless: true, args: ["--disable-background-networking",
	"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"]});
const context = await browser.newContext({serviceWorkers: "block", acceptDownloads: true, viewport: {width: 1365, height: 900}});
await context.route("**/*", (route) => route.request().url().startsWith(origin + "/") ? route.continue() : route.abort());

let page;
let pageErrors = [];
async function usePage(build) {
	if (page) {
		await page.close();
		// Let the old build's SharedWorker go before the other build starts.
		await wait(3000);
	}
	current = build;
	page = await context.newPage();
	page.setDefaultTimeout(60_000);
	pageErrors = [];
	page.on("pageerror", (error) => {
		const text = `${error.name}: ${error.message}`.slice(0, 300);
		// Service workers are blocked in this test, so the app's update check finds no
		// registration. Main shows the same message; count it, do not fail on it.
		if (text === "TypeError: Cannot read properties of undefined (reading 'waiting')") {
			result.serviceWorkerCheckErrors = (result.serviceWorkerCheckErrors ?? 0) + 1;
		} else {
			pageErrors.push(text);
		}
	});
	return page;
}

async function dbInfo(lid) {
	return page.evaluate(async (lid) => {
		const get = (request) => new Promise((ok, fail) => { request.onsuccess = () => ok(request.result); request.onerror = () => fail(request.error); });
		const names = (await indexedDB.databases()).map((d) => d.name);
		if (!names.includes(`league${lid}`)) return {exists: false};
		const db = await get(indexedDB.open(`league${lid}`));
		try {
			const stores = Array.from(db.objectStoreNames);
			const count = async (name) => stores.includes(name) ? get(db.transaction(name).objectStore(name).count()) : undefined;
			return {exists: true, version: db.version, stores, players: await count("players"), games: await count("games"),
				journal: await count("playerDayJournal")};
		} finally {
			db.close();
		}
	}, lid);
}

async function statusText() {
	return page.locator(".dropdown-links .nav-link").first().innerText().catch(() => "");
}

async function openLeague(lid) {
	await page.goto(`${origin}/l/${lid}`);
	await page.locator("#play-button:visible").first().waitFor({timeout: 120_000});
}

async function importLeague(path) {
	await page.goto(origin + "/new_league");
	await page.locator("select").filter({has: page.locator('option[value="custom-rosters"]')}).selectOption("custom-rosters");
	await page.locator('input[type="file"]').setInputFiles(path);
	await page.getByText("Done!", {exact: true}).waitFor({timeout: 300_000});
	await page.getByLabel("Pick your team").selectOption(String(userTid));
	await page.getByRole("button", {name: /^(?:Create|Import) League/i}).click();
	await page.waitForURL(/\/l\/\d+(?:[/?]|$)/, {timeout: 300_000});
	const lid = Number(new URL(page.url()).pathname.split("/")[2]);
	await page.locator("#play-button:visible").first().waitFor({timeout: 120_000});
	return lid;
}

async function play(lid, label) {
	const before = await dbInfo(lid);
	await page.locator("#play-button:visible").first().click();
	await page.locator(".play-button-wrapper .dropdown-item:visible").filter({hasText: new RegExp(`^${label}(?! \\()`)}).first().click();
	const started = Date.now();
	let idle = 0;
	while (Date.now() - started < 900_000) {
		await wait(1000);
		const text = await statusText();
		idle = /Idle/.test(text) && Date.now() - started > 3000 ? idle + 1 : 0;
		if (idle >= 4) break;
	}
	assert(idle >= 4, `${label} did not finish`);
	const after = await dbInfo(lid);
	return {before, after, ms: Date.now() - started};
}

async function exportLeague(lid, name) {
	await page.goto(`${origin}/l/${lid}/export_league`);
	await page.getByRole("button", {name: "All", exact: true}).click();
	for (const [label, wanted] of [["Streaming download", false], ["Compress (gzip)", false], ["Compress (no extra whitespace)", true]]) {
		const box = page.locator("label", {hasText: label}).locator("input[type=checkbox]").first();
		if (await box.count() === 0) continue;
		if (await box.isChecked() !== wanted) await box.click();
	}
	const started = Date.now();
	const [download] = await Promise.all([
		page.waitForEvent("download", {timeout: 600_000}),
		page.getByRole("button", {name: /Download file/}).click(),
	]);
	const path = join(output, `${name}.json`);
	await download.saveAs(path);
	let raw = await readFile(path);
	if (raw[0] === 0x1f && raw[1] === 0x8b) raw = gunzipSync(raw);
	const json = JSON.parse(raw.toString("utf8"));
	const stores = Object.fromEntries(Object.entries(json).map(([key, value]) => [key, Array.isArray(value) ? value.length : typeof value]));
	await step(`export ${name}`, {lid, bytes: raw.length, sha256: sha(raw), ms: Date.now() - started, stores});
	return json;
}

// Path-level differences between two exports, capped, plus per-section equality.
function diff(a, b, path = "", out = [], limit = 40) {
	if (out.length >= limit) return out;
	if (Object.is(a, b)) return out;
	if (typeof a !== typeof b || Array.isArray(a) !== Array.isArray(b) || a === null || b === null || typeof a !== "object") {
		out.push([path, JSON.stringify(a)?.slice(0, 120), JSON.stringify(b)?.slice(0, 120)]);
		return out;
	}
	if (Array.isArray(a) && a.length !== b.length) out.push([`${path}.length`, a.length, b.length]);
	for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
		if (!(key in a) || !(key in b)) {
			out.push([`${path}.${key}`, key in a ? "present" : "<missing>", key in b ? "present" : "<missing>"]);
		} else {
			diff(a[key], b[key], `${path}.${key}`, out, limit);
		}
		if (out.length >= limit) break;
	}
	return out;
}
function sections(a, b) {
	const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])].sort();
	return Object.fromEntries(keys.map((key) => [key, JSON.stringify(a[key]) === JSON.stringify(b[key])]));
}
const shape = (paths) => [...new Set(paths.map(([path]) => path.replace(/\[\d+\]|\.\d+(?=\.|$)/g, "[]")))].sort();

try {
	// 1. main writes the league.
	await usePage(MAIN);
	const lid = await importLeague(fixture);
	await step("main import", {lid, db: await dbInfo(lid)});
	const week1 = await play(lid, "One week");
	await step("main one week", week1);
	await check("main played games", week1.after.games > week1.before.games, week1);
	await check("main database is version 70 without a journal", week1.after.version === 70 && week1.after.journal === undefined, week1.after);
	const e1Main = await exportLeague(lid, "e1-main");
	await check("main page errors", pageErrors.length === 0, pageErrors);

	// 2. delivery opens main's league in place.
	await usePage(DELIVERY);
	await openLeague(lid);
	const upgraded = await dbInfo(lid);
	await step("delivery opened main league", {db: upgraded});
	await check("upgrade to 72 adds the day journal and keeps every record",
		upgraded.version === 72 && upgraded.journal === 0 && upgraded.players === week1.after.players && upgraded.games === week1.after.games, upgraded);
	const e1Delivery = await exportLeague(lid, "e1-delivery");
	await check("export after upgrade equals main's export", JSON.stringify(e1Delivery) === JSON.stringify(e1Main),
		{sections: sections(e1Main, e1Delivery), diff: diff(e1Main, e1Delivery)});

	// 3. delivery plays; the export in the same session must already contain every day.
	await openLeague(lid);
	const week2 = await play(lid, "One week");
	await step("delivery one week", week2);
	await check("delivery played games", week2.after.games > week2.before.games, week2);
	result.journalDaysBeforeExport = week2.after.journal;
	const e2Live = await exportLeague(lid, "e2-live");
	await check("export flushed the day journal", (await dbInfo(lid)).journal === 0, await dbInfo(lid));
	await page.reload();
	await openLeague(lid);
	const e2Reopened = await exportLeague(lid, "e2-reopened");
	await check("export in the playing session equals export after reopening", JSON.stringify(e2Live) === JSON.stringify(e2Reopened),
		{sections: sections(e2Live, e2Reopened), diff: diff(e2Live, e2Reopened)});
	await check("delivery page errors", pageErrors.length === 0, pageErrors);
	const deliveryDb = await dbInfo(lid);

	// 4. main cannot open the upgraded league, and must not damage it.
	await usePage(MAIN);
	await page.goto(`${origin}/l/${lid}`);
	const opened = await page.locator("#play-button:visible").first().waitFor({timeout: 30_000}).then(() => true, () => false);
	await wait(2000);
	const refusedText = (await page.locator("body").innerText()).slice(0, 1500);
	const afterRefusal = await dbInfo(lid);
	await step("main opens upgraded league", {opened, pageErrors, refusedText, db: afterRefusal});
	await check("main refuses the upgraded league without changing it", !opened &&
		JSON.stringify(afterRefusal) === JSON.stringify(deliveryDb), {opened, afterRefusal, deliveryDb});

	// 5. Rollback: main imports the delivery export.
	await usePage(MAIN);
	const e1Path = join(output, "e1-main.json");
	const controlLid = await importLeague(e1Path);
	const e1RoundTrip = await exportLeague(controlLid, "e1-main-roundtrip");
	const controlDiff = diff(e1Main, e1RoundTrip, "", [], 20000);
	const rollbackLid = await importLeague(join(output, "e2-reopened.json"));
	const e2Main = await exportLeague(rollbackLid, "e2-main-import");
	const rollbackDiff = diff(e2Reopened, e2Main, "", [], 20000);
	const unexplained = shape(rollbackDiff).filter((path) => !shape(controlDiff).includes(path));
	await check("main imports the delivery export with no change beyond any import's own", unexplained.length === 0, {
		control: {sections: sections(e1Main, e1RoundTrip), paths: shape(controlDiff)},
		rollback: {sections: sections(e2Reopened, e2Main), paths: shape(rollbackDiff)},
		unexplained,
	});
	const rollbackDay = await play(rollbackLid, "One day");
	await step("main plays the rolled-back league", rollbackDay);
	await check("rolled-back league keeps playing on main", rollbackDay.after.games > rollbackDay.before.games, rollbackDay);
	await check("rollback page errors", pageErrors.length === 0, pageErrors);

	// 6. The upgraded league is still intact for the delivery build.
	await usePage(DELIVERY);
	await openLeague(lid);
	const e2Again = await exportLeague(lid, "e2-after-refusal");
	await check("upgraded league unchanged after main's refusal", JSON.stringify(e2Again) === JSON.stringify(e2Reopened),
		{diff: diff(e2Reopened, e2Again)});
} catch (error) {
	result.errors.push(String(error?.stack ?? error).slice(0, 2000));
	console.error(error);
} finally {
	await save();
	await browser.close();
	server.close();
}
const failed = result.checks.filter((c) => !c.ok).map((c) => c.name);
console.log(`checks: ${result.checks.length - failed.length}/${result.checks.length} passed${failed.length ? "; failed: " + failed.join("; ") : ""}`);
process.exit(failed.length || result.errors.length ? 1 : 0);
