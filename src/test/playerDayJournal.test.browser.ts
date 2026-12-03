import { deleteDB, openDB } from "@dumbmatter/idb";
import { expect, test } from "vitest";
import { LEAGUE_INDEXEDDB_VERSION } from "../common/index.ts";
import type { Player } from "../common/types.ts";
import connectLeague from "../worker/db/connectLeague.ts";
import getAll from "../worker/db/getAll.ts";
import {
	diffPlayerForJournal,
	rememberCommittedPlayerJournal,
	type PlayerDayJournal,
} from "../worker/db/playerDayJournal.ts";

test("an appended game day survives reopen and a later aborted day rolls back", async () => {
	const lid = 744_000 + Math.floor(Math.random() * 10_000);
	const name = "league" + lid;
	const original = {
		pid: 3, tid: 0, draft: {year: 2011},
		stats: [{season: 2018, gp: 82}, {season: 2019, gp: 82}, {season: 2020, gp: 15}],
	} as Player;

	// Open a previously upgraded (71) database with an ordinary player row.
	const previous = await openDB(name, 71, {
		upgrade(db) {
			db.createObjectStore("players", {keyPath: "pid"});
			db.createObjectStore("games", {keyPath: "gid"});
		},
	});
	await previous.put("players", original);
	previous.close();

	let db = await connectLeague(lid);
	try {
		expect(db.version).toBe(LEAGUE_INDEXEDDB_VERSION);
		const first = structuredClone(original);
		first.stats[2].gp++;
		first.stats[2].updated = undefined;
		const edit = diffPlayerForJournal(original, first);
		expect(edit).toBeDefined();
		expect(edit && "reset" in edit).toBe(false);

		const append = db.transaction(["players", "playerDayJournal", "games"], "readwrite");
		const journal = { changes: [edit!] } satisfies PlayerDayJournal;
		await append.objectStore("playerDayJournal").add(journal);
		await append.objectStore("games").put({gid: 1, season: 2020} as any);
		await append.done;
		expect(await db.get("players", 3)).toEqual(original);
		rememberCommittedPlayerJournal(db, journal);
		expect(await getAll(db.transaction("players").store, 3)).toStrictEqual([first]);

		const second = structuredClone(first);
		second.stats[2].updated = -0;
		const sparse = diffPlayerForJournal(first, second);
		expect(sparse && "stats" in sparse && sparse.stats).toStrictEqual({
			length: 3,
			rows: [],
			fields: [[2, [["updated", -0]]]],
		});
		const nextDay = db.transaction(["playerDayJournal", "games"], "readwrite");
		await nextDay.objectStore("playerDayJournal").add({changes: [sparse!]});
		await nextDay.objectStore("games").put({gid: 2, season: 2020} as any);
		await nextDay.done;

		const later = structuredClone(second);
		later.stats[2].gp++;
		const failed = db.transaction(["playerDayJournal", "games"], "readwrite");
		const failedDone = failed.done.catch(() => undefined);
		await failed.objectStore("playerDayJournal").add({changes: [diffPlayerForJournal(second, later)!]});
		await failed.objectStore("games").put({gid: 3, season: 2020} as any);
		failed.abort();
		await failedDone;

		db.close();
		db = await connectLeague(lid);
		expect(await db.get("players", 3)).toStrictEqual(second);
		expect(await db.get("games", 1)).toMatchObject({gid: 1});
		expect(await db.get("games", 2)).toMatchObject({gid: 2});
		expect(await db.get("games", 3)).toBeUndefined();
		expect(await db.count("playerDayJournal")).toBe(0);
	} finally {
		db.close();
		await deleteDB(name);
	}
});
