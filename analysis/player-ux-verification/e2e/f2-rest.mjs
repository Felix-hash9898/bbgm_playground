// Feature 2: rest a player for the next game from the Roster page.
// Expected: Rest is a per-player toggle next to Lock; the Minutes column shows
// the rested player at 0 and teammates covering the minutes; nothing is
// written to the player's injury or the rotation plan; after the next game
// the box score says "DNP - Rest" and the request is gone.
import {
	BASE,
	check,
	clickPlay,
	createLeague,
	finish,
	launch,
	save,
	shot,
	toWorker,
	w,
	waitIdle,
	wJson,
} from "./lib.mjs";

const NAME = `f2-rest-${process.env.LABEL ?? "build"}`;
const { browser, page, errors } = await launch();

const userState = (page, pid) =>
	wJson(
		page,
		`(async () => {
			const tid = bbgm.g.get("userTid");
			const t = await bbgm.idb.cache.teams.get(tid);
			const p = await bbgm.idb.cache.players.get(${pid});
			return {
				phase: bbgm.g.get("phase"),
				restNextGame: t.restNextGame ?? null,
				rotation: t.basketballRotation ?? null,
				injury: p.injury,
				tid: p.tid,
			};
		})()`,
	);

const restProbe = (page, label) =>
	wJson(
		page,
		`(async () => {
			const tid = bbgm.g.get("userTid");
			const t = await bbgm.idb.cache.teams.get(tid);
			const stored = await bbgm.idb.league.get("teams", tid);
			const marker = self.__restProbe;
			self.__restProbe ??= "${label}";
			return {
				label: "${label}",
				workerMarker: marker ?? null,
				cache: t.restNextGame ?? null,
				indexedDB: stored?.restNextGame ?? null,
				dirty: bbgm.idb.cache._dirty,
				openCheckpoint: !!bbgm.idb.cache._mutationCheckpoint,
				phase: bbgm.g.get("phase"),
			};
		})()`,
	);

const restButton = (page, name) =>
	page.getByRole("button", {
		name: new RegExp(`^(Rest|Cancel rest) for ${name} next game$`),
	});

const rowOf = (page, name) =>
	page.locator("tbody tr", { has: restButton(page, name) });

try {
	const lid = await createLeague(page);
	await w(page, `await bbgm.league.setGameAttributes({ injuryRate: 0 });`);
	await toWorker(page, "playMenu", "untilRegularSeason");
	await waitIdle(page);

	const starter = await wJson(
		page,
		`(async () => {
			const tid = bbgm.g.get("userTid");
			const players = await bbgm.idb.cache.players.indexGetAll("playersByTid", tid);
			players.sort((a, b) => a.rosterOrder - b.rosterOrder);
			const p = players.find((p) => p.injury.gamesRemaining === 0);
			return {
				pid: p.pid,
				name: p.firstName + " " + p.lastName,
				abbrev: bbgm.g.get("teamInfoCache")[tid].abbrev,
				season: bbgm.g.get("season"),
				tid,
			};
		})()`,
	);
	const before = await userState(page, starter.pid);

	await page.goto(`${BASE}/l/${lid}/roster`);
	await restButton(page, starter.name).waitFor();
	await shot(page, `${NAME}-1-roster`);

	// Rest
	await restButton(page, starter.name).click();
	await page.waitForFunction(
		(name) =>
			[...document.querySelectorAll("button[aria-pressed='true']")].some(
				(b) => b.getAttribute("aria-label") === `Cancel rest for ${name} next game`,
			),
		starter.name,
	);
	const row = rowOf(page, starter.name);
	check(
		(await restButton(page, starter.name).innerText()).trim() === "Resting",
		"the Rest button shows the player is resting",
	);
	await row
		.getByLabel("Current injury-effective planned minutes: 0")
		.waitFor({ timeout: 10000 })
		.then(
			() => check(true, "the Minutes column shows 0 minutes for the rested player"),
			() => check(false, "the Minutes column shows 0 minutes for the rested player"),
		);
	const covering = await page
		.locator("span[aria-label^='Current injury-effective planned minutes: ']")
		.count();
	check(covering >= 2, `teammates pick up the minutes (${covering} adjusted rows)`);
	await shot(page, `${NAME}-2-resting`);

	const resting = await userState(page, starter.pid);
	check(
		JSON.stringify(resting.restNextGame?.pids) === JSON.stringify([starter.pid]),
		"the request is saved for the next game",
	);
	check(
		resting.injury.gamesRemaining === 0 && resting.injury.type === "Healthy",
		"resting does not create an injury",
	);
	check(
		JSON.stringify(resting.rotation) === JSON.stringify(before.rotation),
		"resting does not change the rotation plan",
	);

	// Cancel, then rest again
	await restButton(page, starter.name).click();
	await page.waitForFunction(
		(name) =>
			[...document.querySelectorAll("button")].some(
				(b) => b.getAttribute("aria-label") === `Rest for ${name} next game`,
			),
		starter.name,
	);
	const cancelled = await userState(page, starter.pid);
	check(cancelled.restNextGame === null, "cancelling removes the request");
	check(
		(await row.getByLabel("Current injury-effective planned minutes: 0").count()) === 0,
		"cancelling restores the player's minutes",
	);
	await restButton(page, starter.name).click();
	await page.waitForFunction(
		(name) =>
			[...document.querySelectorAll("button")].some(
				(b) => b.getAttribute("aria-label") === `Cancel rest for ${name} next game`,
			),
		starter.name,
	);

	// Still there after a reload, once autosave has written it (every
	// change in the app is saved that way, within a few seconds)
	await page.waitForFunction(
		async () =>
			(await window.bbgm.toWorker(
				"main",
				"evalOnWorker",
				"console.log(String(bbgm.idb.cache._dirty))",
			)) === "false",
		null,
		{ polling: 500, timeout: 30000 },
	);
	const probes = [await restProbe(page, "before-reload")];
	await page.reload();
	await page.waitForFunction(() => window.bbgm?.toWorker !== undefined);
	probes.push(await restProbe(page, "after-reload"));
	await restButton(page, starter.name).waitFor();
	probes.push(await restProbe(page, "after-roster"));
	console.log(`rest probes: ${JSON.stringify(probes)}`);
	save(`${NAME}-probes.json`, probes);
	check(
		(await restButton(page, starter.name).innerText()).trim() === "Resting",
		"the request survives a page reload",
	);
	const beforeGame = await userState(page, starter.pid);

	// Play the user's next game. Days without a user game do not consume it.
	let game;
	for (let i = 0; i < 5 && !game; i++) {
		await clickPlay(page, "One day");
		await page.waitForTimeout(300);
		await waitIdle(page);
		game = await wJson(
			page,
			`(async () => {
				const games = await bbgm.idb.cache.games.getAll();
				const g = games
					.filter((g) => g.teams.some((t) => t.tid === ${starter.tid}))
					.sort((a, b) => b.gid - a.gid)[0];
				if (!g) return null;
				const t = g.teams.find((t) => t.tid === ${starter.tid});
				const p = t.players.find((p) => p.pid === ${starter.pid});
				return {
					gid: g.gid,
					box: p ?? null,
					teamMinutes: t.players.reduce((sum, p) => sum + p.min, 0),
				};
			})()`,
		);
	}
	check(game !== null && game !== undefined, "the user's next game was played");
	check(game?.box?.rest === true, "the box score marks the player as rested");
	check(game?.box?.min === 0, "the rested player did not play");
	check(game?.box?.injury?.gamesRemaining === 0, "the box score shows no injury");
	check(game?.teamMinutes >= 239.9, `the team still played full minutes (${game?.teamMinutes})`);

	const after = await userState(page, starter.pid);
	check(after.restNextGame === null, "the request ends after the game");
	check(
		after.injury.gamesRemaining === 0 && after.injury.type === "Healthy",
		"the player is still healthy after the game",
	);
	check(
		JSON.stringify(after.rotation) === JSON.stringify(beforeGame.rotation),
		"the rotation plan is unchanged after the game",
	);

	await page.goto(
		`${BASE}/l/${lid}/game_log/${starter.abbrev}/${starter.season}/${game.gid}`,
	);
	await page.getByText("DNP - Rest").first().waitFor({ timeout: 30000 }).then(
		() => check(true, "the box score page shows DNP - Rest"),
		() => check(false, "the box score page shows DNP - Rest"),
	);
	await shot(page, `${NAME}-3-boxscore`);

	await page.goto(`${BASE}/l/${lid}/roster`);
	await restButton(page, starter.name).waitFor();
	check(
		(await restButton(page, starter.name).innerText()).trim() === "Rest",
		"the Roster page shows the player available again",
	);
	check(
		(await rowOf(page, starter.name)
			.getByLabel("Current injury-effective planned minutes: 0")
			.count()) === 0,
		"the player's minutes are back after the game",
	);

	// The worker may log the expected rejection below, so check errors here.
	check(errors.length === 0, `no page errors (${errors.join(" | ")})`);

	// Resting cannot leave fewer than five available players
	const healthy = await wJson(
		page,
		`(async () => {
			const tid = bbgm.g.get("userTid");
			const players = await bbgm.idb.cache.players.indexGetAll("playersByTid", tid);
			return players.filter((p) => p.injury.gamesRemaining === 0).map((p) => p.pid);
		})()`,
	);
	let rested = 0;
	let rejection;
	for (const pid of healthy) {
		try {
			await toWorker(page, "main", "setBasketballRestNextGame", {
				tid: starter.tid,
				pid,
				rest: true,
			});
			rested += 1;
		} catch (error) {
			rejection = String(error);
			break;
		}
	}
	check(
		rested === healthy.length - 5 && /fewer than 5/.test(rejection ?? ""),
		`resting stops at five available players (${rested} of ${healthy.length}: ${rejection})`,
	);
	for (const pid of healthy) {
		await toWorker(page, "main", "setBasketballRestNextGame", {
			tid: starter.tid,
			pid,
			rest: false,
		});
	}
	const cleared = await userState(page, starter.pid);
	check(cleared.restNextGame === null, "cancelling every request clears it");

	save(`${NAME}-state.json`, { before, resting, beforeGame, game, after });
} catch (error) {
	check(false, `scenario ran to completion (${error?.stack ?? error})`);
	await shot(page, `${NAME}-error`).catch(() => {});
} finally {
	await browser.close();
	finish(NAME);
}
