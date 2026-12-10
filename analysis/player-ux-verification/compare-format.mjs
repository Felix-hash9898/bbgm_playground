// Fails only on lines this branch leaves unformatted that base did not have.
// Some files were already not oxfmt-clean at base, so a whole-file
// `oxfmt --check` would blame the branch for them.
// Usage: node compare-format.mjs <baseDir> <changed.txt>
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const [baseDir, listFile] = process.argv.slice(2);
const files = fs.readFileSync(listFile, "utf8").split("\n").filter(Boolean);
const work = path.resolve(".fmtcheck");
fs.rmSync(work, { recursive: true, force: true });

const unformattedLines = (label, root, file) => {
	const src = path.join(root, file);
	if (!fs.existsSync(src)) {
		return new Map();
	}
	const copy = path.join(work, label, file);
	fs.mkdirSync(path.dirname(copy), { recursive: true });
	fs.copyFileSync(src, copy);
	execFileSync("pnpm", ["exec", "oxfmt", copy], { stdio: "ignore" });
	let diff = "";
	try {
		execFileSync("diff", [src, copy], { encoding: "utf8" });
	} catch (error) {
		diff = error.stdout;
	}
	const counts = new Map();
	for (const line of diff.split("\n")) {
		if (line.startsWith("< ")) {
			const key = line.slice(2).trim();
			counts.set(key, (counts.get(key) ?? 0) + 1);
		}
	}
	return counts;
};

let failed = false;
for (const file of files) {
	const head = unformattedLines("head", ".", file);
	const base = unformattedLines("base", baseDir, file);
	const added = [];
	for (const [line, count] of head) {
		const extra = count - (base.get(line) ?? 0);
		if (extra > 0) {
			added.push(line);
		}
	}
	if (added.length > 0) {
		failed = true;
		console.log(`FAIL ${file}: newly unformatted lines`);
		for (const line of added) {
			console.log(`  ${line}`);
		}
	} else {
		console.log(`ok   ${file}`);
	}
}
fs.rmSync(work, { recursive: true, force: true });
process.exitCode = failed ? 1 : 0;
