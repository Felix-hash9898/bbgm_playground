// Feature 1: One Day across the trade deadline, clicked in the real UI.
// Expected on the fixed build: the "Trade Deadline" box is replaced by the
// next game in the same update that ends the deadline, never shown after the
// phase changed, and the top bar always keeps an upcoming game.
import {
	BASE,
	check,
	clickPlay,
	createLeague,
	finish,
	getFrames,
	launch,
	markFrame,
	save,
	shot,
	startFrameRecorder,
	toWorker,
	w,
	waitIdle,
} from "./lib.mjs";

const NAME = `f1-deadline-${process.env.LABEL ?? "build"}`;
const { browser, page, errors } = await launch();
try {
	const lid = await createLeague(page);
	await toWorker(page, "playMenu", "untilRegularSeason");
	await waitIdle(page);
	await w(page, `await bbgm.league.setGameAttributes({ injuryRate: 0 });`);
	for (let i = 0; i < 10; i++) {
		const left = Number(
			await w(page, `console.log(await bbgm.season.getDaysLeftSchedule("tradeDeadline"))`),
		);
		if (left <= 1) {
			break;
		}
		await w(page, `await bbgm.game.play(${left - 1}, {})`);
		await waitIdle(page);
	}

	await page.goto(`${BASE}/l/${lid}`);
	await page.waitForSelector(".league-top-bar");
	await page.waitForTimeout(1500);
	await startFrameRecorder(page);

	// Day before the deadline
	await markFrame(page, "click-eve");
	await clickPlay(page, "One day");
	await page.waitForTimeout(300);
	await waitIdle(page);
	await page.waitForTimeout(1000);
	const eve = await page.evaluate(() => window.bbgm.useLocal.getState());
	check(eve.phase === 1, "before the deadline the phase is the regular season");
	await shot(page, `${NAME}-1-eve`);

	// The deadline itself
	await markFrame(page, "click-deadline");
	await clickPlay(page, "One day");
	await page.waitForTimeout(300);
	await waitIdle(page);
	await page.waitForTimeout(2000);
	await shot(page, `${NAME}-2-after-deadline`);

	// Next game day
	await markFrame(page, "click-next");
	await clickPlay(page, "One day");
	await page.waitForTimeout(300);
	await waitIdle(page);
	await page.waitForTimeout(1000);
	await shot(page, `${NAME}-3-next-day`);

	const frames = await getFrames(page);
	save(`${NAME}-frames.json`, frames);
	const start = frames.findIndex((f) => f.mark === "click-deadline");
	const end = frames.findIndex((f) => f.mark === "click-next");
	const deadlineFrames = frames.slice(start + 1, end).filter((f) => !f.mark);
	const last = deadlineFrames.at(-1);

	check(last?.phase === 2, "the deadline click moves to after the trade deadline");
	check(
		!deadlineFrames.some((f) => f.phase === 2 && f.deadlineShown),
		"Trade Deadline is never shown after the deadline has passed",
	);
	const removedAt = deadlineFrames.findIndex((f) => !f.deadlineInState);
	check(
		removedAt >= 0 &&
			deadlineFrames.slice(removedAt).every((f) => f.upcomingTids !== null),
		"once the deadline leaves the top bar, an upcoming game is always shown",
	);
	check(
		last?.upcomingTids?.every((tid) => tid >= 0) === true,
		"after the deadline the top bar shows a real upcoming game",
	);
	const userTid = Number(await w(page, `console.log(bbgm.g.get("userTid"))`));
	check(
		last?.upcomingTids?.includes(userTid) === true,
		"the upcoming game is the user's team's next game",
	);
	const after = frames.slice(end + 1).filter((f) => !f.mark);
	check(
		after.every((f) => !f.deadlineShown),
		"the next day never brings the deadline back",
	);
	check(errors.length === 0, `no page errors (${errors.join(" | ")})`);
	for (const f of deadlineFrames) {
		console.log(JSON.stringify(f));
	}
} finally {
	await browser.close();
	finish(NAME);
}
