import { afterEach, describe, expect, test, vi } from "vitest";
import * as uiTransport from "./toUI.ts";
import logEvent, { beginGameDayNotifications } from "./logEvent.ts";

const sent: string[] = [];

describe("game-day notifications", () => {
	afterEach(() => {
		sent.length = 0;
		vi.restoreAllMocks();
	});

	const neverAnsweringTab = () => {
		// A tab that was closed or reloaded never answers.
		vi.spyOn(uiTransport, "default").mockImplementation(((
			name: string,
			args: any[],
		) => {
			if (name === "showEvent") {
				sent.push(args[0].text);
			}
			return new Promise(() => {});
		}) as any);
	};

	test("are held until commit, then sent in order without waiting for the UI", async () => {
		neverAnsweringTab();
		const notifications = beginGameDayNotifications();
		await logEvent({ type: "info", text: "first", saveToDb: false } as any);
		await logEvent({ type: "info", text: "second", saveToDb: false } as any);
		expect(sent).toEqual([]);

		let committed = false;
		void notifications.commit().then(() => {
			committed = true;
		});
		await new Promise((resolve) => setTimeout(resolve, 0));

		expect(committed).toBe(true);
		expect(sent).toEqual(["first", "second"]);
	});

	test("are dropped on rollback", async () => {
		neverAnsweringTab();
		const notifications = beginGameDayNotifications();
		await logEvent({ type: "info", text: "lost", saveToDb: false } as any);
		notifications.rollback();
		expect(sent).toEqual([]);
	});
});
