/** Read a static preseason counterfactual and apply the game's OVR function. */
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import ovr from "../../../../src/worker/core/player/ovr.basketball.ts";

const players = JSON.parse(readFileSync(0, "utf8"));
const practice = new Set(["stre", "endu", "oiq", "diq", "pss", "reb"]);
const probes = [
	["observed", 0, false],
	["half of later support gains", .5, true],
	["all later support gains", 1, true],
	["all later gains", 1, false],
];
const outcomes = [];
for (const player of players) {
	const { current, future, ...opening } = player;
	assert.equal(ovr(current), opening.ovr);
	for (const [scenario, share, supportOnly] of probes) {
		const ratings = { ...current };
		for (const key of Object.keys(current)) {
			if (key !== "hgt" && (!supportOnly || practice.has(key))) {
				const improvement = Math.max(0, future[key] - current[key]);
				ratings[key] += Math.round(share * improvement);
			}
		}
		outcomes.push({ ...opening, scenario, hypothetical: ovr(ratings) });
	}
}
process.stdout.write(JSON.stringify(outcomes));
