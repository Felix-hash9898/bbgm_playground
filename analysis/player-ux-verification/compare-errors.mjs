// Report errors present in the branch output but not in the base output.
// Line/column numbers are dropped so unrelated line shifts do not count.
// Usage: node compare-errors.mjs <kind> <base.txt> <head.txt>
import { readFileSync } from "node:fs";

const [kind, basePath, headPath] = process.argv.slice(2);

const normalize = (text) => {
	const counts = new Map();
	for (const raw of text.split("\n")) {
		const line = raw.trim();
		let key;
		if (kind === "tsc") {
			const m = line.match(/^(.+?)\(\d+,\d+\): error (TS\d+): (.*)$/);
			if (m) {
				key = `${m[1]}: ${m[2]}: ${m[3]}`;
			}
		} else {
			// eslint --format unix: path:line:col: message [Error/rule]
			const m = line.match(/^(.+?):\d+:\d+: (.*)$/);
			if (m) {
				key = `${m[1].replace(/^.*?\/(src|analysis|tools)\//, "$1/")}: ${m[2]}`;
			}
		}
		if (key) {
			counts.set(key, (counts.get(key) ?? 0) + 1);
		}
	}
	return counts;
};

const base = normalize(readFileSync(basePath, "utf8"));
const head = normalize(readFileSync(headPath, "utf8"));
const added = [];
for (const [key, n] of head) {
	const extra = n - (base.get(key) ?? 0);
	if (extra > 0) {
		added.push(`${extra}x ${key}`);
	}
}
const total = (m) => [...m.values()].reduce((a, b) => a + b, 0);
console.log(`${kind}: base ${total(base)} errors, branch ${total(head)} errors, new ${added.length}`);
for (const line of added) {
	console.log(`NEW ${line}`);
}
if (added.length > 0) {
	process.exitCode = 1;
}
