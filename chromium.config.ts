import base from "./vitest.config.ts";

export default {
	...base,
	test: {
		...base.test,
		projects: base.test?.projects?.flatMap(project =>
			typeof project === "object" && project.test?.name === "browser"
				? [{
						...project,
						test: {
							...project.test,
							browser: { ...project.test.browser, instances: [{ browser: "chromium" }] },
						},
					}]
				: [],
		),
	},
};
