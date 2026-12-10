import sys
from lib import find, load
start, seed = int(sys.argv[1]), int(sys.argv[2])
for arm in sys.argv[3:]:
    try:
        d = load(find(arm, start, seed, "fd"))
    except AssertionError:
        print(arm, "missing"); continue
    picks = []
    for p in d["players"]:
        for t in p["transactions"]:
            if t["type"] == "draft" and t["season"] == start and t["phase"] == -1:
                r0 = [r for r in p["ratings"] if r["season"] == start][0]
                picks.append((t.get("pickNum"), f'{p["firstName"]} {p["lastName"]}', start - p["born"], r0["ovr"], r0["pot"]))
    picks.sort()
    print(f"{arm} FD {start}: " + "; ".join(f"{n}.{nm}({a},{o}/{pt})" for n, nm, a, o, pt in picks[:30]))
    ages = [a for _, _, a, _, _ in picks[:30]]
    print(f"   mean age top30 {sum(ages)/30:.1f}; <=22 in top30: {sum(a<=22 for a in ages)}; >=31: {sum(a>=31 for a in ages)}")
