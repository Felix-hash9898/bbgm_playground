// Feature 3: God Mode Regrow on the Player page.
// A short season is played through to the next preseason so the real yearly
// growth (newPhasePreseason) runs. Then one player is regrown in the
// preseason and another in the regular season after games were played.
// Expected: only that player's growth is replaced, from the recorded
// baseline; age, contract, injuries, stats and other players are unchanged;
// derived values are consistent; the league-wide count (2 per season) is
// enforced and survives a reload.
import {
	BASE,
	check,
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

const NAME = `f3-regrow-${process.env.LABEL ?? "build"}`;
const { browser, page, errors } = await launch();

const phaseOf = (page) => wJson(page, `bbgm.g.get("phase")`);

const advanceToPreseason = async (page, fromSeason) => {
	for (let i = 0; i < 40; i++) {
		const { phase, season } = await wJson(
			page,
			`({ phase: bbgm.g.get("phase"), season: bbgm.g.get("season") })`,
		);
		if (phase === 0 && season > fromSeason) {
			return season;
		}
		const action = {
			0: "untilRegularSeason",
			1: "untilPlayoffs",
			2: "untilPlayoffs",
			3: "throughPlayoffs",
			4: "untilDraft",
			5: "untilEnd",
			6: "untilResignPlayers",
			8: "untilPreseason",
		}[phase];
		if (phase === 7) {
			await w(page, `await bbgm.phase.newPhase(8, {})`);
		} else {
			await toWorker(page, "playMenu", action);
		}
		await waitIdle(page);
	}
	throw new Error("Did not reach the next preseason");
};

// Everything about a player that Regrow must not change, plus its ratings
const playerState = (page, pid) =>
	wJson(
		page,
		`(async () => {
			const p = structuredClone(await bbgm.idb.cache.players.get(${pid}));
			const check = structuredClone(p);
			await bbgm.player.updateValues(check);
			const last = p.ratings.at(-1);
			const growth = p.ratings[p.growthBaseline?.ratingsIndex ?? -1];
			const { ratings, value, valueNoPot, valueFuzz, valueNoPotFuzz, growthBaseline, ...rest } = p;
			return {
				ratings,
				growthBaseline,
				unrelated: rest,
				statsJson: JSON.stringify(p.stats),
				value,
				valueRecomputed: check.value,
				lastOvrRecomputed: bbgm.player.ovr(last),
				lastSkillsRecomputed: bbgm.player.skills(last),
				lastPosRecomputed: typeof p.pos === "string" ? p.pos : bbgm.player.pos(last),
				growthOvr: growth?.ovr,
				age: bbgm.g.get("season") - p.born.year,
			};
		})()`,
	);

const otherPlayers = (page, pid) =>
	wJson(
		page,
		`(async () => {
			const players = await bbgm.idb.cache.players.getAll();
			return Object.fromEntries(
				players
					.filter((p) => p.pid !== ${pid})
					.map((p) => [p.pid, JSON.stringify(p.ratings)]),
			);
		})()`,
	);

const regrowButton = (page) =>
	page.getByRole("button", { name: /^Regrow \(\d left\)$/ });

const regrowInUI = async (page, lid, pid, expectedUsesLeftAfter) => {
	await page.goto(`${BASE}/l/${lid}/player/${pid}`);
	await regrowButton(page).waitFor();
	await regrowButton(page).click();
	const dialog = page.locator(".modal.show");
	await dialog.waitFor();
	const text = await dialog.innerText();
	check(
		/may be better or worse/.test(text) && /cannot be undone/.test(text),
		"the confirmation says the result is random and final",
	);
	await dialog.getByRole("button", { name: "Regrow", exact: true }).click();
	await page.waitForFunction(
		async (count) =>
			(await window.bbgm.toWorker(
				"main",
				"evalOnWorker",
				`console.log(JSON.stringify(bbgm.g.get("regrowUses")?.count ?? 0))`,
			)) === String(count),
		2 - expectedUsesLeftAfter,
		{ polling: 250, timeout: 60000 },
	);
	await page
		.getByRole("button", { name: `Regrow (${expectedUsesLeftAfter} left)` })
		.waitFor({ timeout: 30000 })
		.then(
			() => check(true, `the button shows ${expectedUsesLeftAfter} uses left`),
			() => check(false, `the button shows ${expectedUsesLeftAfter} uses left`),
		);
};

const verifyRegrow = (label, before, after, othersBefore, othersAfter) => {
	const idx = before.growthBaseline.ratingsIndex;
	check(
		after.ratings.length === before.ratings.length,
		`${label}: no ratings rows added or removed`,
	);
	check(
		JSON.stringify(after.ratings.slice(0, idx)) ===
			JSON.stringify(before.ratings.slice(0, idx)),
		`${label}: earlier seasons' ratings are unchanged`,
	);
	const growth = after.ratings[idx];
	check(
		growth.season === before.growthBaseline.season &&
			growth.fuzz === before.growthBaseline.ratings.fuzz,
		`${label}: the growth row keeps its season and scouting fuzz`,
	);
	check(
		JSON.stringify(after.growthBaseline) === JSON.stringify(before.growthBaseline),
		`${label}: the growth baseline is unchanged, so repeats start from it`,
	);
	check(after.age === before.age, `${label}: age is unchanged (${after.age})`);
	check(
		JSON.stringify(after.unrelated) === JSON.stringify(before.unrelated),
		`${label}: contract, injuries, team, awards and other fields are unchanged`,
	);
	check(
		after.statsJson === before.statsJson,
		`${label}: season stats are unchanged`,
	);
	const last = after.ratings.at(-1);
	check(after.lastOvrRecomputed === last.ovr, `${label}: OVR matches the new ratings`);
	check(
		JSON.stringify(after.lastSkillsRecomputed) === JSON.stringify(last.skills),
		`${label}: skills match the new ratings`,
	);
	check(after.lastPosRecomputed === last.pos, `${label}: position matches the new ratings`);
	check(after.value === after.valueRecomputed, `${label}: value matches the new ratings`);
	const changed = Object.keys(othersBefore).filter(
		(pid) => othersBefore[pid] !== othersAfter[pid],
	);
	check(changed.length === 0, `${label}: no other player's ratings changed (${changed.length})`);
};

try {
	const lid = await createLeague(page);
	// God Mode the way its page turns it on, then a short season. Spectator
	// mode keeps roster rules from stopping the phase changes.
	await toWorker(page, "main", "updateGameAttributes", {
		godMode: true,
		godModeInPast: true,
	});
	const setup = await w(
		page,
		`await bbgm.league.setGameAttributes({
			spectator: true,
			numGames: 4,
			numGamesDiv: null,
			numGamesConf: null,
		});
		console.log(JSON.stringify({
			godMode: bbgm.g.get("godMode"),
			spectator: bbgm.g.get("spectator"),
			numGames: bbgm.g.get("numGames"),
		}));`,
	);
	console.log(`setup: ${setup}`);
	check(
		/"godMode":true/.test(setup) && /"spectator":true/.test(setup),
		"God Mode and spectator mode are on",
	);
	const season0 = await wJson(page, `bbgm.g.get("season")`);

	// Before any yearly growth: not eligible, with the reason shown
	const anyPid = await wJson(
		page,
		`(await bbgm.idb.cache.players.indexGetAll("playersByTid", bbgm.g.get("userTid")))[0].pid`,
	);
	await page.goto(`${BASE}/l/${lid}/player/${anyPid}`);
	await regrowButton(page).waitFor();
	check(await regrowButton(page).isDisabled(), "no Regrow before this league's first yearly growth");
	check(
		/no yearly growth/.test((await regrowButton(page).getAttribute("title")) ?? ""),
		"the disabled button explains why",
	);

	const season1 = await advanceToPreseason(page, season0);
	check(season1 === season0 + 1, `reached the next preseason (${season1})`);

	// Player A: young player on a team, regrown in the preseason
	const pidA = await wJson(
		page,
		`(async () => {
			const players = (await bbgm.idb.cache.players.getAll()).filter(
				(p) => p.tid >= 0 && p.growthBaseline?.season === bbgm.g.get("season"),
			);
			players.sort((a, b) => b.born.year - a.born.year);
			return players[0].pid;
		})()`,
	);
	const beforeA = await playerState(page, pidA);
	const othersBeforeA = await otherPlayers(page, pidA);
	check(beforeA.growthBaseline?.season === season1, "the preseason growth recorded a baseline");
	await regrowInUI(page, lid, pidA, 1);
	await shot(page, `${NAME}-1-after-first`);
	const afterA = await playerState(page, pidA);
	verifyRegrow("preseason", beforeA, afterA, othersBeforeA, await otherPlayers(page, pidA));

	// Saved: survives a reload once autosave ran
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
	await page.reload();
	await page
		.getByRole("button", { name: "Regrow (1 left)" })
		.waitFor({ timeout: 30000 })
		.then(
			() => check(true, "the remaining count survives a reload"),
			() => check(false, "the remaining count survives a reload"),
		);
	const reloadedA = await playerState(page, pidA);
	check(
		JSON.stringify(reloadedA.ratings) === JSON.stringify(afterA.ratings),
		"the new ratings survive a reload",
	);

	// Regular season, after games: player B
	await toWorker(page, "playMenu", "untilRegularSeason");
	await waitIdle(page);
	await w(page, `await bbgm.game.play(2, {})`);
	await waitIdle(page);
	check((await phaseOf(page)) === 1, "now in the regular season");
	const pidB = await wJson(
		page,
		`(async () => {
			const season = bbgm.g.get("season");
			const played = new Set();
			for (const game of await bbgm.idb.cache.games.getAll()) {
				if (game.season !== season) continue;
				for (const t of game.teams) {
					for (const p of t.players) {
						if (p.min > 0) played.add(p.pid);
					}
				}
			}
			for (const p of await bbgm.idb.cache.players.getAll()) {
				if (p.pid === ${pidA} || p.tid < 0 || p.growthBaseline?.season !== season) continue;
				if (played.has(p.pid)) return p.pid;
			}
			return null;
		})()`,
	);
	check(pidB !== null, "found a player with games this season");
	const gamesBefore = await wJson(page, `(await bbgm.idb.cache.games.getAll()).length`);
	const beforeB = await playerState(page, pidB);
	const othersBeforeB = await otherPlayers(page, pidB);
	await regrowInUI(page, lid, pidB, 0);
	const afterB = await playerState(page, pidB);
	verifyRegrow("regular season", beforeB, afterB, othersBeforeB, await otherPlayers(page, pidB));
	check(
		(await wJson(page, `(await bbgm.idb.cache.games.getAll()).length`)) === gamesBefore,
		"played games are unchanged",
	);

	// No third use this season
	await page.goto(`${BASE}/l/${lid}/player/${pidA}`);
	await regrowButton(page).waitFor();
	check(await regrowButton(page).isDisabled(), "the button is disabled at 0 left");
	let rejection = "";
	try {
		await toWorker(page, "main", "regrowPlayer", pidA);
	} catch (error) {
		rejection = String(error);
	}
	check(/2 times this season/.test(rejection), `a third Regrow is refused (${rejection})`);
	check(
		JSON.stringify((await playerState(page, pidA)).ratings) ===
			JSON.stringify(reloadedA.ratings),
		"a refused Regrow changes nothing",
	);

	// Draft prospects are not eligible
	const prospect = await wJson(
		page,
		`(await bbgm.idb.cache.players.indexGetAll("playersByTid", -2))[0]?.pid ?? null`,
	);
	if (prospect !== null) {
		await page.goto(`${BASE}/l/${lid}/player/${prospect}`);
		await regrowButton(page).waitFor();
		check(
			/Draft prospects/.test((await regrowButton(page).getAttribute("title")) ?? ""),
			"draft prospects are not eligible",
		);
	}

	save(`${NAME}-state.json`, { beforeA, afterA, beforeB, afterB });
	check(errors.length === 0, `no page errors (${errors.join(" | ")})`);
} catch (error) {
	check(false, `scenario ran to completion (${error?.stack ?? error})`);
	await shot(page, `${NAME}-error`).catch(() => {});
} finally {
	await browser.close();
	finish(NAME);
}
