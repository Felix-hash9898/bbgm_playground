"""Install a small fixed-roster experiment in the disposable Actions checkout."""
from pathlib import Path
import os

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TEMPLATE = HERE.parent / "next" / "cloud" / "attribution.test.ts.in"


def swap(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


def install():
    assert os.environ.get("GITHUB_ACTIONS") == "true"
    assert Path(os.environ["GITHUB_WORKSPACE"]).resolve() == REPO
    text = TEMPLATE.read_text()
    text = swap(text, 'from "./continuousGrowth.ts";', 'from "../next/entryGrowth.ts";')
    text = swap(text, 'import * as v5 from "../independentGrowthV5.ts";',
                'import { getUsageSelectionWeights } from "../../../../src/worker/core/GameSim.basketball/shotPriority.ts";')
    text = swap(text, 'import shouldRetire from "../../../../src/worker/core/player/shouldRetire.ts";', '')
    text = swap(text, 'type RetirementPlayer = Parameters<typeof shouldRetire>[0];',
                'type RatedPlayer = ReturnType<typeof player.generate>;')
    text = swap(text, 'subject: RetirementPlayer', 'subject: RatedPlayer')
    start = text.index("const games = 12;")
    end = text.index("const byId", start)
    text = text[:start] + """const games = 24;
const cases = [
    ["lopezbr01", 5, "age"], ["jordade01", 5, "age"],
    ["jamesle01", 5, "age"], ["korveky01", 4, "age"],
    ["youngtr01", 0, "offense"], ["thompkl01", 0, "offense"],
    ["davisan02", 0, "offense"],
] as const;
type ProbeKind = typeof cases[number][2];
const body = new Set(["stre", "spd", "jmp", "endu"]);
const profiles: Profile[] = ["../next/fixed_profiles.json", "./mature_profiles.json"].flatMap(file =>
    JSON.parse(readFileSync(new URL(file, import.meta.url), "utf8")));
""" + text[end:]
    start = text.index("function ratingsVariants(")
    end = text.index("function makeRoster(", start)
    text = text[:start] + """function ratingsVariants(profile: Profile, years: number, kind: ProbeKind): ProbeRating[] {
    const age = profile.startAge + years;
    const opening = profile.ratings;
    if (kind === "offense") {
        const tune = (keys: (keyof typeof opening)[], delta: number) => {
            const tuned = {...opening};
            for (const key of keys) {
                tuned[key] = Math.max(0, Math.min(100, opening[key] + delta));
            }
            return tuned;
        };
        const offense = ["ins", "dnk", "fg", "tp", "drb", "oiq"] as const;
        return [
            {label: "opening", age, ratings: opening},
            {label: "age only", age: age + 8, ratings: opening},
            {label: "three plus 15", age, ratings: tune(["tp"], 15)},
            {label: "midrange plus 15", age, ratings: tune(["fg"], 15)},
            {label: "offense plus 15", age, ratings: tune([...offense], 15)},
            {label: "offense minus 15", age, ratings: tune([...offense], -15)},
        ];
    }

    // The intervention always evaluates loseCreation against the natural
    // trajectory. Body is restored only on the rating sheet passed to GameSim.
    const career = (ablation?: continuous.GrowthAblation) => {
        let ratings = opening;
        let state = continuous.createGrowthState(18426551);
        for (let n = 1; n <= years; n++) {
            ({ratings, state} = continuous.developRatings(ratings, profile.startAge + n, state,
                0, profile.yearsPro + n, ablation));
        }
        return ratings;
    };
    const normal = career();
    const withoutLoss = career("no-late-role-shift");
    const withFreshBody = (ratings: typeof opening) => Object.fromEntries(
        continuous.ratingKeys.map(key => [key, body.has(key) ? opening[key] : ratings[key]]),
    ) as typeof opening;
    return [
        {label: "opening", age: profile.startAge, ratings: opening},
        {label: "age only", age, ratings: opening},
        {label: "aged body and technical loss", age, ratings: normal},
        {label: "aged body without technical loss", age, ratings: withoutLoss},
        {label: "fresh body and technical loss", age, ratings: withFreshBody(normal)},
        {label: "fresh body without technical loss", age, ratings: withFreshBody(withoutLoss)},
    ];
}

""" + text[end:]
    text = swap(text, "const plan = entrant.plannedMinutes;", """const plan = entrant.plannedMinutes;
    // Equal fatigue and the same four teammate slots. This is the exact
    // native shooter-selection mapping at a neutral usage setting.
    const weights = getUsageSelectionWeights([entrant, ...loaded[0].player.filter(p => p.id !== 5).slice(0, 4)]
        .map(p => ({usage: p.compositeRating.usage, usageBias: 1, fatigueFactor: 1})));
    const composites = entrant.compositeRating;""")
    text = swap(text, "teamRank, plan, min: counts.min, pts: counts.pts, fga: counts.fga,",
                """teamRank, plan, shotShare: weights.shares[0], composites,
        min: counts.min, pts: counts.pts, fga: counts.fga, tp: counts.tp, ft: counts.ft,
        rim: counts.fgaAtRim, rimMade: counts.fgAtRim,
        mid: counts.fgaMidRange, midMade: counts.fgMidRange,
        differential: result.team[0].stat.pts - result.team[1].stat.pts,""")
    start = text.index("async function fixedRetirement()")
    end = text.index('test.runIf(process.env.GITHUB_ACTIONS === "true")("measure body', start)
    text = text[:start] + text[end:]
    text = swap(text, "for (const [id, years] of cases)", "for (const [id, years, kind] of cases)")
    text = swap(text, "ratingsVariants(subject, years);", "ratingsVariants(subject, years, kind);")
    text = swap(text, "rows.push({ id, mode, replicate, arm: probe.label, age: probe.age,",
                "rows.push({ id, kind, mode, replicate, arm: probe.label, age: probe.age, ratings: probe.ratings,")
    text = swap(text, "JSON.stringify({ rows, retirement: await fixedRetirement() })", "JSON.stringify({ rows })")
    text = swap(text, "}, 180_000);", "}, 450_000);")
    (HERE / "game_probe.test.ts").write_text(text)


if __name__ == "__main__":
    install()
