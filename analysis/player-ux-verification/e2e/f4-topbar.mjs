// Top bar, Play Menu, All-Star and trade deadline after advancing games.
// Drives the real Play menu: single days, a week, until the trade deadline
// and across it, until the All-Star events and through them, a month (more
// than 16 days, so held results cross several publishing points), until the
// playoffs and a playoff day. After every step the top bar must list every
// saved result of the user's team (and the All-Star Game) in order, followed
// by exactly the next upcoming entry, all of it rendered. During the whole
// run, an unplayed entry must never sit in front of a played one (the top
// bar stops at the first unplayed entry, hiding everything after it).
import {
	check,
	clickPlay,
	createLeague,
	finish,
	launch,
	save,
	shot,
	w,
	waitNotBusy,
	wJson,
} from "./lib.mjs";

const NAME = `f4-topbar-${process.env.LABEL ?? "build"}`;
const { browser, page, errors } = await launch();
const steps = [];

const startBlockRecorder = () =>
	page.evaluate(() => {
		window.__topBarViolations = [];
		const record = (state) => {
			const games = state.games ?? [];
			const firstUnplayed = games.findIndex((g) => g.teams[0].pts === undefined);
			if (
				firstUnplayed >= 0 &&
				games.slice(firstUnplayed + 1).some((g) => g.teams[0].pts !== undefined)
			) {
				window.__topBarViolations.push({
					t: Math.round(performance.now()),
					gids: games.map((g) => `${g.gid}${g.teams[0].pts === undefined ? "?" : ""}`),
				});
			}
		};
		record(window.bbgm.useLocal.getState());
		window.bbgm.useLocal.subscribe(record);
	});

const snapshot = async () => {
	await waitNotBusy(page);
	await page.waitForTimeout(800);
	const ui = await page.evaluate(() => {
		const s = window.bbgm.useLocal.getState();
		const bar = document.querySelector(".league-top-bar");
		return {
			games: s.games.map((g) => ({
				gid: g.gid,
				played: g.teams[0].pts !== undefined,
				tids: g.teams.map((t) => t.tid),
			})),
			menu: s.playMenuOptions.map((o) => o.id),
			// children: the show/hide toggle plus one box per shown game
			boxes: bar ? bar.children.length - 1 : 0,
			statusText: s.statusText,
		};
	});
	const db = await wJson(
		page,
		`(async () => {
			const season = bbgm.g.get("season");
			const tid = bbgm.g.get("userTid");
			const processed = await bbgm.getProcessedGames({ tid, season, includeAllStarGame: true });
			const schedule = await bbgm.season.getSchedule();
			const next = schedule.find(
				(g) =>
					g.homeTid === tid ||
					g.awayTid === tid ||
					(g.homeTid === -1 && g.awayTid === -2) ||
					(g.homeTid === -3 && g.awayTid === -3),
			);
			return {
				played: processed.map((g) => g.gid).reverse(),
				upcoming: next ? { gid: next.gid, tids: [next.homeTid, next.awayTid] } : null,
				phase: bbgm.g.get("phase"),
			};
		})()`,
	);
	return { ui, db };
};

const verify = async (label, extra = () => {}) => {
	const { ui, db } = await snapshot();
	steps.push({ label, ui, db });
	const playedUI = ui.games.filter((g) => g.played).map((g) => g.gid);
	const missing = db.played.filter((gid) => !playedUI.includes(gid));
	check(missing.length === 0, `${label}: every saved result is in the top bar (missing ${JSON.stringify(missing)})`);
	check(
		JSON.stringify(playedUI) === JSON.stringify(db.played),
		`${label}: results in order (${playedUI.length} shown, ${db.played.length} saved)`,
	);
	const unplayed = ui.games.filter((g) => !g.played);
	if (db.upcoming) {
		check(
			unplayed.length === 1 &&
				unplayed[0].gid === db.upcoming.gid &&
				ui.games.at(-1).gid === db.upcoming.gid,
			`${label}: the next entry is the upcoming ${JSON.stringify(db.upcoming.tids)} (UI ${JSON.stringify(unplayed)})`,
		);
	} else {
		check(unplayed.length === 0, `${label}: no stale upcoming entry (${JSON.stringify(unplayed)})`);
	}
	check(ui.boxes === ui.games.length, `${label}: all ${ui.games.length} entries are rendered (${ui.boxes})`);
	check(!ui.menu.includes("stop"), `${label}: the Play menu is back from Stop (${ui.menu.join(",")})`);
	extra({ ui, db });
	return { ui, db };
};

const play = async (label, menuLabel) => {
	await clickPlay(page, menuLabel);
	await page.waitForTimeout(300);
	return verify(label);
};

try {
	await createLeague(page);
	if (process.env.LABEL !== "base") {
		const footer = await page.locator("footer").first().innerText();
		check(
			footer.includes("PX9r · UX ec151ea49"),
			`the footer names the PX9r + player UX build (${footer.replace(/\s+/g, " ").slice(0, 120)})`,
		);
	}
	await w(page, `await bbgm.league.setGameAttributes({ injuryRate: 0 });`);
	await startBlockRecorder();
	await clickPlay(page, "Until regular season");
	await verify("regular season start", ({ db }) =>
		check(db.phase === 1, "regular season start: phase is the regular season"),
	);

	await play("one day (1)", "One day");
	await play("one day (2)", "One day");
	await play("one week", "One week");

	await clickPlay(page, "Until trade deadline");
	await page.waitForTimeout(300);
	await verify("until trade deadline", ({ ui, db }) => {
		check(
			JSON.stringify(db.upcoming?.tids) === "[-3,-3]",
			"until trade deadline: the deadline is next",
		);
		check(
			!ui.menu.includes("untilTradeDeadline"),
			"until trade deadline: the menu no longer offers it",
		);
	});
	await shot(page, `${NAME}-1-deadline-next`);

	await play("one week across the deadline", "One week").then(({ ui, db }) => {
		check(db.phase === 2, "after the deadline: phase is after the trade deadline");
		check(
			!ui.games.some((g) => g.tids[0] === -3),
			"after the deadline: no deadline entry remains",
		);
		check(
			!ui.menu.includes("untilTradeDeadline"),
			"after the deadline: the menu no longer offers it",
		);
	});

	await clickPlay(page, "Until All-Star");
	await page.waitForTimeout(300);
	await verify("until All-Star", ({ ui, db }) => {
		check(
			JSON.stringify(db.upcoming?.tids) === "[-1,-2]",
			"until All-Star: the All-Star Game is next",
		);
		check(ui.menu.includes("viewAllStar"), "until All-Star: the menu offers the All-Star events");
	});
	// No full page load anywhere: it would rebuild the top bar from scratch
	await shot(page, `${NAME}-2-all-star-next`);

	await play("All-Star day", "One day").then(({ ui }) => {
		const asg = ui.games.find((g) => g.tids[0] === -1 && g.tids[1] === -2);
		check(asg?.played === true, "All-Star day: the All-Star Game result is in the top bar");
		check(!ui.menu.includes("viewAllStar"), "All-Star day: the menu no longer offers it");
	});

	const month = await play("one month", "One month");
	await shot(page, `${NAME}-3-after-month`);

	// A month can already finish the regular season and start the playoffs
	if (month.db.phase < 3) {
		await clickPlay(page, "Until playoffs");
		await page.waitForTimeout(300);
	}
	await verify("in the playoffs", ({ ui, db }) => {
		check(db.phase === 3, "in the playoffs: phase is the playoffs");
		check(ui.menu.includes("throughPlayoffs"), "in the playoffs: the playoffs menu is shown");
	});
	await play("playoff day", "One day");
	await shot(page, `${NAME}-4-playoffs`);

	const violations = await page.evaluate(() => window.__topBarViolations);
	check(
		violations.length === 0,
		`no unplayed entry ever sat in front of a played one (${violations.length}: ${JSON.stringify(violations.slice(0, 3))})`,
	);
	save(`${NAME}-steps.json`, { steps, violations });
	check(errors.length === 0, `no page errors (${errors.join(" | ")})`);
} catch (error) {
	check(false, `scenario ran to completion (${error?.stack ?? error})`);
	await shot(page, `${NAME}-error`).catch(() => {});
	save(`${NAME}-steps.json`, { steps });
} finally {
	await browser.close();
	finish(NAME);
}
