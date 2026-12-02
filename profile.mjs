import { readFile } from "node:fs/promises";
import { SourceMap } from "node:module";
import { join } from "node:path";

async function originalFrames(frames, buildRoot, maps) {
	if (!buildRoot) return frames;
	for (const frame of frames) {
		const [, script, line, column] = frame.callFrame;
		if (typeof script !== "string" || !/^\/gen\/[\w.-]+\.js$/.test(script) || line < 0 || column < 0) continue;
		if (!maps.has(script)) {
			const path = join(buildRoot, script + ".map");
			const map = await readFile(path, "utf8")
				.then(text => new SourceMap(JSON.parse(text))).catch(() => undefined);
			maps.set(script, map);
		}
		const source = maps.get(script)?.findEntry(line, column);
		if (source?.originalSource) {
			const file = source.originalSource.replaceAll("\\", "/");
			const marker = file.lastIndexOf("/src/");
			frame.source = {
				file: marker >= 0 ? file.slice(marker + 1) : file.split("/").at(-1),
				line: source.originalLine + 1,
				column: source.originalColumn + 1,
				name: source.name,
			};
		}
	}
	return frames;
}

// Browser-wide CPU trace, including actual renderer and worker threads.
export async function startProfile(browser, buildRoot) {
	const session = await browser.newBrowserCDPSession();
	await session.send("Tracing.start", {
		transferMode: "ReturnAsStream",
		traceConfig: {
			recordMode: "recordUntilFull",
			includedCategories: ["devtools.timeline", "v8", "disabled-by-default-v8.cpu_profiler"],
		},
	});
	return async () => {
		try {
			const completed = new Promise(resolve => session.once("Tracing.tracingComplete", resolve));
			await session.send("Tracing.end");
			const { stream, dataLossOccurred } = await completed;
			const chunks = [];
			for (;;) {
				const { data, eof, base64Encoded } = await session.send("IO.read", { handle: stream });
				chunks.push(base64Encoded ? Buffer.from(data, "base64").toString() : data);
				if (eof) break;
			}
			await session.send("IO.close", { handle: stream });
			const traces = JSON.parse(chunks.join("")).traceEvents;
			const threads = new Map();
			const eventsByName = new Map();
			for (const e of traces) {
				const key = `${e.pid}/${e.tid}`;
				const t = threads.get(key) ?? { pid: e.pid, tid: e.tid, nodes: new Map(), parents: new Map(), samples: [], timeDeltas: [], gcMs: 0 };
				if (e.name === "thread_name") t.name = e.args.name;
				if (e.name === "ProfileChunk") {
					const { cpuProfile, timeDeltas } = e.args.data;
					for (const node of cpuProfile.nodes ?? []) { t.nodes.set(node.id, node.callFrame); if (node.parent !== undefined) t.parents.set(node.id, node.parent); }
					t.samples.push(...(cpuProfile.samples ?? []));
					t.timeDeltas.push(...(timeDeltas ?? []));
				}
				if (e.ph === "X" && /MinorGC|MajorGC/.test(e.name)) t.gcMs += (e.dur ?? 0) / 1000;
				threads.set(key, t);
				eventsByName.set(e.name, (eventsByName.get(e.name) ?? 0) + 1);
			}
			const profiles = [];
			const maps = new Map();
			for (const t of threads.values()) {
				if (!t.samples.length && t.gcMs === 0) continue;
				const counts = new Map();
				const inclusive = new Map();
				const frameKey = frame => JSON.stringify([frame.functionName, frame.url?.replace(/^https?:\/\/127\.0\.0\.1:\d+/, ""), frame.lineNumber, frame.columnNumber]);
				for (let i = 0; i < t.samples.length; i++) {
					const seen = new Set();
					for (let id = t.samples[i], depth = 0; id !== undefined && depth < 400; id = t.parents.get(id), depth++) {
						const f = t.nodes.get(id);
						if (!f) continue;
						const k = frameKey(f);
						if (seen.has(k)) continue;
						seen.add(k);
						const acc = inclusive.get(k) ?? { samples: 0, sampledMs: 0 };
						acc.samples++;
						acc.sampledMs += (t.timeDeltas[i] ?? 0) / 1000;
						inclusive.set(k, acc);
					}
					const frame = t.nodes.get(t.samples[i]);
					if (!frame) continue;
					const script = frame.url?.replace(/^https?:\/\/127\.0\.0\.1:\d+/, "");
					const key = JSON.stringify([frame.functionName, script, frame.lineNumber, frame.columnNumber]);
					const acc = counts.get(key) ?? { samples: 0, sampledMs: 0 };
					acc.samples++;
					acc.sampledMs += (t.timeDeltas[i] ?? 0) / 1000;
					counts.set(key, acc);
				}
				const top = [...counts].sort((a, b) => b[1].sampledMs - a[1].sampledMs).slice(0, Number(process.env.BBGM_PROFILE_TOP ?? 35))
					.map(([callFrame, counts]) => ({ callFrame: JSON.parse(callFrame), ...counts }));
				const topInclusive = [...inclusive].sort((a, b) => b[1].sampledMs - a[1].sampledMs)
					.slice(0, Number(process.env.BBGM_PROFILE_TOP ?? 35))
					.map(([callFrame, counts]) => ({ callFrame: JSON.parse(callFrame), ...counts }));
				profiles.push({
					topInclusive: t.parents.size ? await originalFrames(topInclusive, buildRoot, maps) : undefined,
					name: t.name,
					tid: t.tid,
					sampled: t.samples.length,
					gcMs: t.gcMs,
					top: await originalFrames(top, buildRoot, maps),
				});
			}
			return { dataLossOccurred, profiles, note: "CPU trace samples include idle; async IndexedDB waiting is independently timed." };
		} finally {
			await session.detach();
		}
	};
}
