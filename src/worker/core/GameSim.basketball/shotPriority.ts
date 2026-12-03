export type ShotPriorityInput = {
	usage: number;
	usageBias: number;
	fatigueFactor: number;
};

export type ShotPriorityPlayerContext = {
	baselineShare: number;
	adjustedShare: number;
	shareRatio: number;
	excessShare: number;
	incrementalFraction: number;
};

export type ShotPriorityContext = {
	players: ShotPriorityPlayerContext[];
	baselineWeights: number[];
	adjustedWeights: number[];
	teamDisplacement: number;
};

export const SHOT_PRIORITY_SHARE_EPSILON = 1e-12;

export const isNeutralUsageBias = (usageBias: number) =>
	usageBias === 1 || !Number.isFinite(usageBias) || usageBias <= 0;

export const fillUsageWeightsInto = (
	players: {
		compositeRating: { usage?: number };
		usageBias?: number;
		stat: { energy: number };
	}[],
	fatigueFactorByIndex: number[],
	outWeights: number[],
): number => {
	const n = players.length;
	let totalBeforeFloor = 0;
	let hasOverflow = false;

	for (let i = 0; i < n; i++) {
		const p = players[i]!;
		const usage = p.compositeRating.usage ?? 0;
		const usageBias = p.usageBias ?? 1;
		const fatigueFactor = fatigueFactorByIndex[i]!;
		const safeUsage = Number.isFinite(usage) ? Math.max(0, usage) : 0;
		const safeUsageBias =
			Number.isFinite(usageBias) && usageBias > 0 ? usageBias : 1;
		const safeFatigue = Number.isFinite(fatigueFactor)
			? Math.max(0, fatigueFactor)
			: 0;
		const raw = safeUsage * safeUsageBias * safeFatigue;
		const value = Number.isFinite(raw) ? raw : 0;
		outWeights[i] = value;
		const weight = value ** 1.25;
		if (!Number.isFinite(weight)) {
			hasOverflow = true;
		} else {
			totalBeforeFloor += weight;
		}
	}

	if (hasOverflow) {
		let max = 0;
		for (let i = 0; i < n; i++) {
			if (outWeights[i]! > max) {
				max = outWeights[i]!;
			}
		}
		totalBeforeFloor = 0;
		for (let i = 0; i < n; i++) {
			const weight = max > 0 ? (outWeights[i]! / max) ** 1.25 : 0;
			outWeights[i] = weight;
			totalBeforeFloor += weight;
		}
	} else {
		for (let i = 0; i < n; i++) {
			outWeights[i] = outWeights[i]! ** 1.25;
		}
	}

	if (!Number.isFinite(totalBeforeFloor) || totalBeforeFloor <= 0) {
		for (let i = 0; i < n; i++) {
			outWeights[i] = 0;
		}
		return 0;
	}

	const floor = 0.05 * totalBeforeFloor;
	let totalAfterFloor = 0;
	for (let i = 0; i < n; i++) {
		const w = outWeights[i]! < floor ? floor : outWeights[i]!;
		outWeights[i] = w;
		totalAfterFloor += w;
	}

	if (!Number.isFinite(totalAfterFloor) || totalAfterFloor <= 0) {
		for (let i = 0; i < n; i++) {
			outWeights[i] = 0;
		}
		return 0;
	}

	return totalAfterFloor;
};

export const getUsageWeights = (players: ShotPriorityInput[]) => {
	const values = players.map(({ usage, usageBias, fatigueFactor }) => {
		const safeUsage = Number.isFinite(usage) ? Math.max(0, usage) : 0;
		const safeUsageBias =
			Number.isFinite(usageBias) && usageBias > 0 ? usageBias : 1;
		const safeFatigue = Number.isFinite(fatigueFactor)
			? Math.max(0, fatigueFactor)
			: 0;
		const value = safeUsage * safeUsageBias * safeFatigue;
		return Number.isFinite(value) ? value : 0;
	});
	let weights = values.map((value) => value ** 1.25);

	// The normal path above exactly matches ratingArray. Scale only as an
	// overflow fallback; common scaling does not affect the floor or shares.
	if (weights.some((weight) => !Number.isFinite(weight))) {
		const max = Math.max(0, ...values);
		weights =
			max > 0
				? values.map((value) => (value / max) ** 1.25)
				: values.map(() => 0);
	}

	const totalBeforeFloor = weights.reduce((sum, weight) => sum + weight, 0);
	if (!Number.isFinite(totalBeforeFloor) || totalBeforeFloor <= 0) {
		return { weights: players.map(() => 0), total: 0 };
	}

	const floor = 0.05 * totalBeforeFloor;
	weights = weights.map((weight) => Math.max(weight, floor));
	const totalAfterFloor = weights.reduce((sum, weight) => sum + weight, 0);

	if (!Number.isFinite(totalAfterFloor) || totalAfterFloor <= 0) {
		return { weights: players.map(() => 0), total: 0 };
	}

	return { weights, total: totalAfterFloor };
};

export const getUsageSelectionWeights = (players: ShotPriorityInput[]) => {
	const { weights, total } = getUsageWeights(players);
	return {
		weights,
		shares: total > 0
			? weights.map((weight) => weight / total)
			: players.map(() => 1 / players.length),
	};
};

export const getShotPriorityContext = (
	players: ShotPriorityInput[],
): ShotPriorityContext => {
	if (players.length === 0) {
		return {
			players: [],
			baselineWeights: [],
			adjustedWeights: [],
			teamDisplacement: 0,
		};
	}

	// Most lineups use the neutral bias. Reuse its identical calculation, while
	// keeping the public weight arrays independent for callers.
	const neutral = players.every(({ usageBias }) =>
		isNeutralUsageBias(usageBias),
	);
	const baseline = getUsageSelectionWeights(
		neutral ? players : players.map((player) => ({ ...player, usageBias: 1 })),
	);
	const adjusted = neutral ? baseline : getUsageSelectionWeights(players);

	const playerContexts = baseline.shares.map((baselineShare, index) => {
		const rawAdjustedShare = adjusted.shares[index]!;
		const adjustedShare =
			Math.abs(rawAdjustedShare - baselineShare) < SHOT_PRIORITY_SHARE_EPSILON
				? baselineShare
				: rawAdjustedShare;
		let shareRatio = baselineShare > 0 ? adjustedShare / baselineShare : 1;
		if (
			!Number.isFinite(shareRatio) ||
			Math.abs(shareRatio - 1) < SHOT_PRIORITY_SHARE_EPSILON
		) {
			shareRatio = 1;
		}
		const excessShare = Math.max(adjustedShare - baselineShare, 0);
		const incrementalFraction =
			adjustedShare > 0 ? excessShare / adjustedShare : 0;

		return {
			baselineShare,
			adjustedShare,
			shareRatio,
			excessShare,
			incrementalFraction,
		};
	});

	const teamDisplacement = playerContexts.reduce(
		(sum, context) => sum + context.excessShare,
		0,
	);

	return {
		players: playerContexts,
		baselineWeights: baseline.weights,
		adjustedWeights: neutral ? [...adjusted.weights] : adjusted.weights,
		teamDisplacement,
	};
};
